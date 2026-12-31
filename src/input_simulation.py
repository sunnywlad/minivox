import subprocess
import os
import signal
import time
from pynput.keyboard import Controller as PynputController, Key as PynputKey

import windows

from focused_app import typing_in_a_terminal
from typed_text import split_erasures
from utils import ConfigManager

def run_command_or_exit_on_failure(command):
    """
    Run a shell command and exit if it fails.

    Args:
        command (list): The command to run as a list of strings.
    """
    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError as e:
        print(f"Error running command: {e}")
        exit(1)

class InputSimulator:
    """
    A class to simulate keyboard input using various methods.
    """

    def __init__(self):
        """
        Initialize the InputSimulator with the specified configuration.
        """
        self.input_method = ConfigManager.get_config_value('post_processing', 'input_method')
        if windows.WINDOWS:
            self.input_method = 'pynput'  # the only one there
        self.dotool_process = None
        self._dotool_done_at = 0.0

        if self.input_method == 'pynput':
            self.keyboard = PynputController()
        elif self.input_method == 'dotool':
            self._initialize_dotool()

    def _initialize_dotool(self):
        """
        Initialize the dotool process for input simulation.
        """
        self.dotool_process = subprocess.Popen("dotool", stdin=subprocess.PIPE, text=True)
        assert self.dotool_process.stdin is not None

    def _terminate_dotool(self):
        """
        Let dotool type what it was given, then end it.
        """
        if not self.dotool_process:
            return
        try:
            self.dotool_process.stdin.close()  # dotool ends after its last command
            self.dotool_process.wait(timeout=self.remaining_typing_seconds() + 1)
        except (OSError, subprocess.TimeoutExpired):
            os.kill(self.dotool_process.pid, signal.SIGINT)
        self.dotool_process = None

    def typewrite(self, text):
        """
        Simulate typing the given text with the specified interval between keystrokes.

        Args:
            text (str): The text to type, after one ERASE per character to take back.
        """
        erased, text = split_erasures(text)
        interval = ConfigManager.get_config_value('post_processing', 'writing_key_press_delay')
        if self.input_method == 'pynput':
            self._typewrite_pynput(erased, text, interval)
        elif self.input_method == 'ydotool':
            self._typewrite_ydotool(erased, text, interval)
        elif self.input_method == 'dotool':
            self._typewrite_dotool(erased, text, interval)

    def _typewrite_pynput(self, erased, text, interval):
        """
        Simulate typing using pynput.

        Args:
            erased (int): How many characters to take back first.
            text (str): The text to type.
            interval (float): The interval between keystrokes in seconds.
        """
        newline = self._keys(self._newline_key()) if windows.WINDOWS and '\n' in text else ['\n']
        for char in [PynputKey.backspace] * erased + list(text):
            keys = newline if char == '\n' else [char]
            if windows.WINDOWS and isinstance(char, str) and char.isprintable():
                keys = [windows.character_key(char)]
            for key in keys:
                self.keyboard.press(key)
            for key in reversed(keys):
                self.keyboard.release(key)
            time.sleep(interval)

    @staticmethod
    def _keys(combination):
        """'shift+enter' as pynput's keys."""
        return [getattr(PynputKey, name, name) for name in combination.split('+')]

    def _typewrite_ydotool(self, erased, text, interval):
        """
        Simulate typing using ydotool.

        Args:
            erased (int): How many characters to take back first.
            text (str): The text to type.
            interval (float): The interval between keystrokes in seconds.
        """
        cmd = "ydotool"
        if erased:
            run_command_or_exit_on_failure([cmd, "key"] + ["14:1", "14:0"] * erased)
        if not text:
            return
        run_command_or_exit_on_failure([
            cmd,
            "type",
            "--key-delay",
            str(interval * 1000),
            "--",
            text,
        ])

    def _typewrite_dotool(self, erased, text, interval):
        """
        Simulate typing using dotool.

        Args:
            erased (int): How many characters to take back first.
            text (str): The text to type.
            interval (float): The interval between keystrokes in seconds.
        """
        assert self.dotool_process and self.dotool_process.stdin
        delay = float(interval or 0.0)
        self.dotool_process.stdin.write(f"typedelay {delay * 1000}\n")
        if erased:  # by default dotool holds each key for 8 ms
            self.dotool_process.stdin.write("keyhold 2\n" + "key backspace\n" * erased
                                            + "keyhold 8\n")
        # A line break is a key of its own: dotool reads one command per line.
        lines = text.split('\n')
        newline_key = self._newline_key() if len(lines) > 1 else None
        for index, line in enumerate(lines):
            if index:
                self.dotool_process.stdin.write(f"key {newline_key}\n")
            if line:
                self.dotool_process.stdin.write(f"type {line}\n")
        self.dotool_process.stdin.flush()

        # dotool types asynchronously from its stdin queue at typedelay per
        # character (default typehold is 0ms, plus minimal uinput/modifier overhead).
        now = time.monotonic()
        per_char = delay + 0.002
        self._dotool_done_at = max(now, self._dotool_done_at) + (erased + len(text)) * per_char

    @staticmethod
    def _newline_key():
        """The key that breaks a line, without sending, where the user is typing.

        Shift+Enter does so in most applications, but many terminals read it as
        Enter, and Ctrl+J is a browser shortcut. When in doubt, the terminal's
        key: at worst it does nothing useful, it never sends.
        """
        options = ConfigManager.get_config_section('post_processing')
        terminal_key = options.get('newline_key') or 'enter'
        elsewhere_key = options.get('newline_key_elsewhere') or terminal_key
        if windows.WINDOWS:
            return windows.newline_key(windows.foreground_program(), terminal_key, elsewhere_key)
        return terminal_key if typing_in_a_terminal() else elsewhere_key

    def remaining_typing_seconds(self):
        """Estimated seconds until asynchronously queued keystrokes finish typing."""
        if self.input_method != 'dotool':
            return 0.0
        return max(0.0, self._dotool_done_at - time.monotonic())

    def cleanup(self):
        """
        Perform cleanup operations, such as terminating the dotool process.
        """
        if self.input_method == 'dotool':
            self._terminate_dotool()

import unittest
from unittest.mock import Mock

from clipboard_watcher import ClipboardWatcher


class OptInTests(unittest.TestCase):
    def test_watcher_does_not_read_until_enabled(self):
        root = Mock()
        callback = Mock()
        watcher = ClipboardWatcher(root, callback)
        self.assertFalse(watcher.enabled)
        watcher.tick()
        root.clipboard_get.assert_not_called()
        callback.assert_not_called()
        watcher.close()

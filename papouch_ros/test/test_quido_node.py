from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import rclpy

from papouch_ros.quido_node import QuidoNode
from papouch_ros_idl.srv import WriteIO


class TestQuidoNode(unittest.TestCase):
    def test_async_inputs_and_writes(self):
        rclpy.init()
        self.addCleanup(rclpy.shutdown)
        client = Mock(
            connect=AsyncMock(), close=AsyncMock(),
            get_info=AsyncMock(return_value=SimpleNamespace(inputs=2)),
            get_input=AsyncMock(side_effect=[False, True]),
            set_change_reporting=AsyncMock(return_value=True),
            set_output=AsyncMock(side_effect=[True, False]),
        )
        publisher = Mock()
        with patch('papouch_ros.quido_node.QuidoETH', return_value=client), \
             patch.object(QuidoNode, 'create_publisher', return_value=publisher):
            node = QuidoNode(eth='test')
        try:
            client.set_change_reporting.assert_awaited_once_with(True)
            message = publisher.publish.call_args.args[0]
            self.assertEqual(list(message.channel), [1, 2])
            self.assertEqual(list(message.state), [False, True])

            callback = client.set_input_change_cb.call_args.args[0]
            node._submit(callback([True, False]))
            self.assertEqual(list(publisher.publish.call_args.args[0].state),
                             [True, False])

            request = WriteIO.Request(channel=[1], state=[1])
            self.assertTrue(node.write_io_cb(request, WriteIO.Response()).retval)
            self.assertFalse(node.write_io_cb(request, WriteIO.Response()).retval)
            self.assertEqual(client.set_output.await_count, 2)
        finally:
            node.destroy_node()
        client.close.assert_awaited_once()

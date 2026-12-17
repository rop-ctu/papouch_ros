from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool

from papouch import QuidoError
from papouch_ros.quido_node import QuidoNode
from papouch_ros_idl.srv import ReadInputs, WriteIO


def mock_input_publishers(publishers):
    def create(node, msg_type, topic, *args, **kwargs):
        if topic.startswith('~/input'):
            return publishers[topic]
        return Node.create_publisher(node, msg_type, topic, *args, **kwargs)

    return patch.object(QuidoNode, 'create_publisher', autospec=True, side_effect=create)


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
        publisher = Mock(topic_name='/quido/inputs')
        with patch('papouch_ros.quido_node.QuidoETH', return_value=client), \
             mock_input_publishers({'~/inputs': publisher}):
            node = QuidoNode(eth='test')
        try:
            client.set_change_reporting.assert_awaited_once_with(True)
            publisher.publish.assert_not_called()

            callback = client.set_input_change_cb.call_args.args[0]
            node._submit(callback([False, True]))
            publisher.publish.assert_not_called()
            node._submit(callback([True, False]))
            publisher.publish.assert_called_once()
            message = publisher.publish.call_args.args[0]
            self.assertEqual(list(message.channel), [1, 2])
            self.assertEqual(list(message.state), [1, 0])

            client.get_input.side_effect = [True, True, QuidoError('Timeout')]
            response = node.read_inputs_cb(ReadInputs.Request(), ReadInputs.Response())
            self.assertTrue(response.retval)
            self.assertEqual(list(response.inputs.channel), [1, 2])
            self.assertEqual(list(response.inputs.state), [1, 1])
            publisher.publish.assert_called_once()
            response = node.read_inputs_cb(ReadInputs.Request(), ReadInputs.Response())
            self.assertFalse(response.retval)
            self.assertEqual(list(response.inputs.state), [])

            request = WriteIO.Request(channel=[1], state=[1])
            self.assertTrue(node.write_io_cb(request, WriteIO.Response()).retval)
            self.assertFalse(node.write_io_cb(request, WriteIO.Response()).retval)
            self.assertEqual(client.set_output.await_count, 2)
        finally:
            node.destroy_node()
        client.close.assert_awaited_once()

    def test_split_inputs_publish_only_changes(self):
        rclpy.init()
        self.addCleanup(rclpy.shutdown)
        client = Mock(
            connect=AsyncMock(), close=AsyncMock(),
            get_info=AsyncMock(return_value=SimpleNamespace(inputs=2)),
            get_input=AsyncMock(side_effect=[False, True]),
            set_change_reporting=AsyncMock(return_value=True),
        )
        aggregate = Mock(topic_name='/quido/inputs')
        first = Mock(topic_name='/quido/input_01')
        second = Mock(topic_name='/quido/input_02')
        with patch('papouch_ros.quido_node.QuidoETH', return_value=client), \
             mock_input_publishers({'~/inputs': aggregate, '~/input_01': first,
                                    '~/input_02': second}):
            node = QuidoNode(eth='test', split_inputs=True)
        self.addCleanup(node.destroy_node)

        self.assertEqual(client.get_input.await_args_list, [call(1), call(2)])
        aggregate.publish.assert_not_called()
        first.publish.assert_not_called()
        second.publish.assert_not_called()

        callback = client.set_input_change_cb.call_args.args[0]
        node._submit(callback([True, True]))
        node._submit(callback([True, True]))
        first.publish.assert_called_once_with(Bool(data=True))
        second.publish.assert_not_called()
        aggregate.publish.assert_called_once()
        self.assertEqual(list(aggregate.publish.call_args.args[0].state), [1, 1])

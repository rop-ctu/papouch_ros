from typing import Optional
import argparse
import asyncio
import sys
from threading import Thread

from rclpy.node import Node
from std_msgs.msg import Bool
from papouch import QuidoError
from papouch.quido_async import QuidoETH, QuidoUSB
from papouch_ros_idl.msg import ReadIO
from papouch_ros_idl.srv import ReadInputs, WriteIO
from . import node_utils as utils

DEFAULT_NODE_NAME = "quido"


class QuidoNode(Node):

    def __init__(self,
                 usb: Optional[str] = None,
                 eth: Optional[str] = None,
                 split_inputs: bool = False,
                 ):
        super().__init__(DEFAULT_NODE_NAME)

        self.quido = None
        self._loop = None
        if usb is not None:
            if eth is not None:
                self.get_logger().error(
                    "Only one of --usb or --eth must be given")
                sys.exit(1)

            self.get_logger().info(f"Connecting to Quido USB on {usb}")
            self.quido = QuidoUSB(usb)

        elif eth is not None:
            self.get_logger().info(f"Connecting to Quido ETH on {eth}")
            self.quido = QuidoETH(eth)
        else:
            self.get_logger().info(
                "Neither --usb nor --eth is given, running in dummy mode")

        try:
            self.inputs_pub = self.create_publisher(ReadIO, '~/inputs', 1)
            self.get_logger().info(f'Publisher started: {self.inputs_pub.topic_name}')
            self._split_inputs = split_inputs
            self._input_publishers = []
            self._last_inputs = None
            if self.quido is not None:
                self._loop = asyncio.new_event_loop()
                # ROS service callbacks can wait without blocking the transport reader.
                self._worker = Thread(target=self._loop.run_forever)
                self._worker.start()
                self._submit(self._start_inputs())
            self.srv = utils.service_server(self, WriteIO, 'io', self.write_io_cb)
            self.read_srv = utils.service_server(
                self, ReadInputs, 'read_inputs', self.read_inputs_cb)
        except BaseException:
            self.destroy_node()
            raise

    def _submit(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result()

    async def _start_inputs(self):
        await self.quido.connect()
        info = await self.quido.get_info()
        if info is None:
            raise QuidoError('Unable to discover Quido input channels')
        self._input_count = info.inputs
        if not self._input_count:
            return
        if self._split_inputs:
            self._input_publishers = [
                self.create_publisher(Bool, f'~/input_{n:02d}', 1)
                for n in range(1, info.inputs + 1)
            ]
            for publisher in self._input_publishers:
                self.get_logger().info(f'Publisher started: {publisher.topic_name}')

        self.quido.set_input_change_cb(self._publish_inputs)
        if not await self.quido.set_change_reporting(True):
            raise QuidoError('Unable to enable Quido input notifications')

        states = await self._read_inputs()
        # A device snapshot takes precedence over the sequential startup reads.
        if self._last_inputs is None:
            await self._publish_inputs(states)

    async def _read_inputs(self):
        return [await self.quido.get_input(n) for n in range(1, self._input_count + 1)]

    @staticmethod
    def _input_message(states):
        return ReadIO(channel=list(range(1, len(states) + 1)),
                      state=[int(state) for state in states])

    async def _publish_inputs(self, states):
        if len(states) != self._input_count:
            self.get_logger().warning('Ignoring Quido snapshot with unexpected input count')
            return

        previous = self._last_inputs
        self._last_inputs = list(states)
        if previous is None or previous == self._last_inputs:
            return

        self.inputs_pub.publish(self._input_message(states))
        for i, state in enumerate(states):
            if state != previous[i]:
                self.get_logger().debug(f'Input {i + 1} changed to {int(state)}')
                if self._split_inputs:
                    self._input_publishers[i].publish(Bool(data=state))

    async def _write_outputs(self, channels, states):
        for channel, state in zip(channels, states):
            if not await self.quido.set_output(channel, state):
                raise QuidoError(f'Quido rejected output write for channel {channel}')
            self.get_logger().debug(f'Output {channel} set to {int(bool(state))}')

    def destroy_node(self):
        try:
            if self._loop is not None:
                try:
                    self._submit(self.quido.close())
                finally:
                    self._loop.call_soon_threadsafe(self._loop.stop)
                    self._worker.join()
                    self._loop.close()
                    self._loop = None
        finally:
            super().destroy_node()

    def read_inputs_cb(self, _request: ReadInputs.Request,
                       response: ReadInputs.Response) -> ReadInputs.Response:
        if self.quido is None:
            return response

        try:
            response.inputs = self._input_message(self._submit(self._read_inputs()))
            response.retval = True
        except QuidoError as e:
            self.get_logger().error(f'Unable to read Quido inputs: {e}')
        return response

    def write_io_cb(self, req: WriteIO.Request, response: WriteIO.Response
                    ) -> WriteIO.Response:
        response.retval = True

        if self.quido is None:  # dummy mode, only log-print info
            for i, s in zip(req.channel, req.state):
                self.get_logger().debug(f'Dummy output {i} requested: {s}')
            return response

        try:
            self._submit(self._write_outputs(req.channel, req.state))

        except QuidoError as e:
            self.get_logger().error(e.__str__())
            response.retval = False

        return response


def main(args=None):
    parser = argparse.ArgumentParser(__name__)
    parser.add_argument("--usb", type=str, required=False)
    parser.add_argument("--eth", type=str, required=False)
    parser.add_argument("--split-inputs", action="store_true",
                        help="Publish each input on a separate Bool topic")

    utils.init_spin_node(args, QuidoNode, parser)


if __name__ == "__main__":
    main()

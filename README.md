# ROS package for Papouch Devices

This package provides ROS related stuff for the communication with the Papouch devices, namely the Quido family of IO modules. 


## Installation

Dependencies:

 - [papouch](https://github.com/rop-ctu/papouch/)


## ROS2

The branch `main` contains the stuf for the last ROS2 ('rolling').


### Run Quido with Docker (ROS 2 Jazzy)

From the repository root:

```sh
git submodule update --init --recursive
docker build -t papouch-quido:jazzy .

# Ethernet (Linux host networking for ROS discovery on the host/LAN)
docker run --rm --name quido --network host papouch-quido:jazzy --eth 192.168.1.254

# USB (replace /dev/ttyUSB0 with your serial device)
docker run --rm --name quido --network host --device /dev/ttyUSB0 papouch-quido:jazzy --usb /dev/ttyUSB0
```

In a second terminal, display input snapshots from inside the running `quido`
container:

```sh
docker exec -it quido /ros_entrypoint.sh \
  bash -c 'source /ws/install/local_setup.bash && exec ros2 topic echo /quido/inputs'
```

Toggle a physical input to see a message; the node does not publish an initial
snapshot. If you started the node with `--split-inputs`, replace `/quido/inputs`
with `/quido/input_01` to watch just the first input. Run the node without device
arguments for dummy mode, which does not publish input messages.

## ROS1

There is `noetic` branch for the ROS1 stuff.

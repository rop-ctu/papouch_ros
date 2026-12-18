FROM ros:jazzy-ros-base

SHELL ["/bin/bash", "-c"]
WORKDIR /ws
COPY papouch src/papouch
COPY papouch_ros src/papouch_ros
COPY papouch_ros_idl src/papouch_ros_idl

# Ubuntu packages this USB dependency, but rosdep has no rule for it.
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3-serial-asyncio \
    && rosdep update --rosdistro "$ROS_DISTRO" \
    && rosdep install --from-paths src/papouch_ros src/papouch_ros_idl \
        --ignore-src --skip-keys python3-serial-asyncio -y \
    && rm -rf /var/lib/apt/lists/* \
    && source "/opt/ros/$ROS_DISTRO/setup.bash" \
    && colcon build --packages-up-to papouch_ros --cmake-args -DBUILD_TESTING=OFF \
    && rm -rf build log src

# Run the node directly so it receives Ctrl-C instead of the ros2 run wrapper.
ENTRYPOINT ["/ros_entrypoint.sh", "bash", "-c", "source /ws/install/local_setup.bash && exec /ws/install/papouch_ros/lib/papouch_ros/quido_node \"$@\"", "--"]
CMD []

#!/bin/bash
# Lets a dockerd run INSIDE a (privileged) container on cgroup v2: move this container's processes into a child
# cgroup and enable the controllers for children (the same trick as the official docker:dind image).
# Used only by the build and test scripts, never by the installed product.
if [ -f /sys/fs/cgroup/cgroup.controllers ]; then
  mkdir -p /sys/fs/cgroup/init
  xargs -rn1 < /sys/fs/cgroup/cgroup.procs > /sys/fs/cgroup/init/cgroup.procs 2>/dev/null || true
  sed -e 's/ / +/g' -e 's/^/+/' < /sys/fs/cgroup/cgroup.controllers > /sys/fs/cgroup/cgroup.subtree_control 2>/dev/null || true
fi

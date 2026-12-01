# Base of the WSL2 root file system: Debian slim + systemd. The Challenge Hub release is installed on top of it
# by build-wsl.sh (with the same install.sh as on Linux). Built on the dev machine WITH internet; the result
# (chub-wsl.tar) needs none.
ARG BASE=debian:bookworm-slim
FROM ${BASE}
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends systemd systemd-sysv dbus iproute2 procps kmod nano less tzdata ca-certificates \
 && apt-get clean && rm -rf /var/lib/apt/lists/* /var/cache/apt/* /usr/share/doc/* /usr/share/man/* \
 && systemctl mask getty.target console-getty.service systemd-timesyncd.service apt-daily.timer apt-daily-upgrade.timer \
      systemd-networkd.service systemd-resolved.service systemd-networkd-wait-online.service \
 && (systemctl mask systemd-logind.service || true)
COPY wsl.conf /etc/wsl.conf

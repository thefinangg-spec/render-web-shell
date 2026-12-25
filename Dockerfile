FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN set -eux; \
    if [ -f /etc/apt/sources.list.d/ubuntu.sources ] && ! grep -q '^Components:.*universe' /etc/apt/sources.list.d/ubuntu.sources; then \
      sed -i '/^Components:/ s/$/ universe/' /etc/apt/sources.list.d/ubuntu.sources; \
    fi; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
      bash ca-certificates curl dnsutils git iproute2 iputils-ping less nano procps ttyd util-linux wget; \
    rm -rf /var/lib/apt/lists/*; \
    useradd --uid 10001 --create-home --home-dir /home/terminal --shell /bin/bash terminal

COPY start.sh /usr/local/bin/start.sh
RUN chmod 0755 /usr/local/bin/start.sh

EXPOSE 10000
ENTRYPOINT ["/usr/local/bin/start.sh"]

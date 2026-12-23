ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG SERVICE_USER
ARG CEPH_VERSION=20.2.5-1noble
ARG CEPH_KEY_SHA256=46207b03a3645e7d6f83790dc6c0fddb6bd08fd5a21843845cb1f294d96d8c3e

LABEL org.opencontainers.image.version="2025.2-h0me-ceph-20.2.5" \
      h0me.ceph.version="20.2.5"

USER root
RUN set -eux; \
    curl -fsSL https://download.ceph.com/keys/release.asc -o /etc/apt/trusted.gpg.d/ceph.asc; \
    echo "${CEPH_KEY_SHA256}  /etc/apt/trusted.gpg.d/ceph.asc" | sha256sum -c -; \
    echo "deb https://download.ceph.com/debian-20.2.5/ noble main" > /etc/apt/sources.list.d/ceph.list; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
      ceph-common=${CEPH_VERSION} \
      librados2=${CEPH_VERSION} \
      librbd1=${CEPH_VERSION} \
      python3-rados=${CEPH_VERSION} \
      python3-rbd=${CEPH_VERSION}; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*

USER ${SERVICE_USER}

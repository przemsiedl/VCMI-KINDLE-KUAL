FROM debian:bookworm-slim
RUN dpkg --add-architecture armhf \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
    git ca-certificates cmake ninja-build pkg-config patch \
    g++-arm-linux-gnueabihf binutils-arm-linux-gnueabihf \
    libboost-date-time-dev:armhf libboost-filesystem-dev:armhf \
    libboost-locale-dev:armhf libboost-program-options-dev:armhf \
    libboost-system-dev:armhf libboost-thread-dev:armhf \
    zlib1g-dev:armhf libminizip-dev:armhf libtbb-dev:armhf libsquish-dev:armhf \
    libsdl2-dev:armhf libsdl2-image-dev:armhf libsdl2-mixer-dev:armhf libsdl2-ttf-dev:armhf \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /work
CMD ["bash", "build-scripts/build-vcmi.sh"]

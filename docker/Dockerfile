#FROM phusion/baseimage:resolute
FROM ubuntu:jammy-20260509

# Prevent interactive prompts during installation
ENV DEBIAN_FRONTEND=noninteractive

ENV BUILD_USER=buildcrate
ENV BUILD_USER_PWD=buildcrate

# Tool Versions
# ZIG: See https://ziglang.org/download/
ENV ZIG_VERSION=0.16.0
# EMSDK: See https://github.com/emscripten-core/emsdk/tags
ENV EMSDK_VERSION=6.0.5
# Doxygen: See https://www.doxygen.nl/download.html
ENV DOXYGEN_VERSION=1.17.0
# CMake version: 4.4.2
ENV CMAKE_VERSION=4.4.2

# Get the cmake that we need - at least 3.25
#RUN wget -O - https://apt.kitware.com/keys/kitware-archive-latest.asc 2>/dev/null | gpg --dearmor | tee /usr/share/keyrings/kitware-archive-keyring.gpg >/dev/null
#RUN echo "deb [signed-by=/usr/share/keyrings/kitware-archive-keyring.gpg] https://apt.kitware.com/ubuntu/ $(lsb_release -cs) main" | tee /etc/apt/sources.list.d/kitware.list >/dev/null

# We will also install the following dev dependency packages
#libx11-dev .................   for X11/Xlib.h
#mesa-common-dev........        for GL/glx.h
#libglu1-mesa-dev .....         for GL/glu.h
#libxrandr-dev ...........      for X11/extensions/Xrandr.h
#libxi-dev ...................  for X11/extensions/XInput.h

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    wget \
    curl \
    python3.10 \
    python3-pip \
    less \
    file \
    vim \
    sudo \
    ca-certificates \
    zip \
    unzip \
#    gnupg \
#    software-properties-common \
#    apt-transport-https \
#   kitware-archive-keyring \
#   cmake \
# DEVELOPMENT TOOLS
    git \
    binutils \
    build-essential \
    gdb \
    make \
    mingw-w64 \
    valgrind \
# LIBRARIES
    #catch2 \
    libncurses-dev \
    libx11-dev \
    mesa-common-dev \
    libglu1-mesa-dev \
    xorg-dev \
    graphviz \
    && rm -rf /var/lib/apt/lists/* \
    && wget https://github.com/Kitware/CMake/releases/download/v${CMAKE_VERSION}/cmake-${CMAKE_VERSION}-linux-x86_64.sh -O /tmp/cmake-install.sh \
    && chmod +x /tmp/cmake-install.sh \
    && mkdir /opt/cmake \
    && /tmp/cmake-install.sh --skip-license --prefix=/opt/cmake \
    && rm /tmp/cmake-install.sh \
    && ln -s /opt/cmake/bin/* /usr/local/bin/

# libcapstone-dev - for Tracy server
#RUN apt-get update -yqq && \
#    apt-get install -yq libcapstone-dev \
#                        libdbus-1-dev \
#                        pkg-config \
#                        libssl-dev \
#                        libegl1-mesa-dev \
#                        libwayland-dev \
#                        libxkbcommon-dev \
#                        libnghttp2-dev \
#                        libidn2-dev \
#                        libssh2-1-dev \
#                        libglfw3-dev


RUN groupadd -g 1000 ${BUILD_USER}
RUN useradd -u 1000 -g ${BUILD_USER} -ms /bin/bash ${BUILD_USER} && \
    echo "${BUILD_USER} ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers && \
    echo "${BUILD_USER}:${BUILD_USER_PWD}" | chpasswd && \
    usermod -aG sudo ${BUILD_USER}

RUN mkdir -p /projects && chown -R ${BUILD_USER}:${BUILD_USER} /projects
ENV BUILDCTRL_FASTAPI_MODE=dev \
    BUILDCRATE_PROJECTS_ROOT=/projects


# Copy and install dependencies first to leverage Docker layer caching
COPY --chown=root:root ./docker/buildcrate-mount-helper /usr/local/libexec/buildcrate-mount-helper
RUN chmod 0755 /usr/local/libexec/buildcrate-mount-helper \
    && printf '%s\n' \
       'Defaults!/usr/local/libexec/buildcrate-mount-helper !requiretty' \
       'buildcrate ALL=(root) NOPASSWD: /usr/local/libexec/buildcrate-mount-helper' \
       > /etc/sudoers.d/buildcrate-mount \
    && chmod 0440 /etc/sudoers.d/buildcrate-mount
COPY --chown=${BUILD_USER}:${BUILD_USER} ./buildctrl/ /buildctrl/
RUN pip install --no-cache-dir --upgrade -r /buildctrl/requirements.txt

USER ${BUILD_USER}
WORKDIR /home/${BUILD_USER}

### ZIG
RUN wget https://ziglang.org/download/${ZIG_VERSION}/zig-x86_64-linux-${ZIG_VERSION}.tar.xz \
    && tar xf zig-x86_64-linux-${ZIG_VERSION}.tar.xz \
    && ln -s zig-x86_64-linux-${ZIG_VERSION} zig \
    && rm zig-x86_64-linux-${ZIG_VERSION}.tar.xz
ENV PATH="/home/${BUILD_USER}/zig:$PATH"

### Emscripten
#RUN git clone https://github.com/emscripten-core/emsdk.git
RUN wget https://github.com/emscripten-core/emsdk/archive/refs/tags/${EMSDK_VERSION}.zip \
    && unzip ${EMSDK_VERSION}.zip && rm ${EMSDK_VERSION}.zip \
    && ln -s /home/${BUILD_USER}/emsdk-${EMSDK_VERSION} /home/${BUILD_USER}/emsdk
WORKDIR /home/${BUILD_USER}/emsdk-${EMSDK_VERSION}
RUN ./emsdk install latest \
 && ./emsdk activate latest \
 && . ./emsdk_env.sh

WORKDIR /home/${BUILD_USER}
### Doxygen
RUN wget https://www.doxygen.nl/files/doxygen-${DOXYGEN_VERSION}.linux.bin.tar.gz \
 && tar xf doxygen-${DOXYGEN_VERSION}.linux.bin.tar.gz \
 && rm doxygen-${DOXYGEN_VERSION}.linux.bin.tar.gz \
 && ln -s doxygen-${DOXYGEN_VERSION} doxygen

ENV PATH="/home/${BUILD_USER}/doxygen/bin:$PATH"

EXPOSE 8000
# The devcontainer selects dev mode to enable hot reload.
CMD ["sh", "-c", "if [ \"${BUILDCTRL_FASTAPI_MODE:-run}\" = dev ]; then exec fastapi dev /buildctrl/main.py --reload-dir /buildctrl --port 8000; else exec fastapi run /buildctrl/main.py --port 8000; fi"]

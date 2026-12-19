#!/usr/bin/env bash
# Run on the Ubuntu VM as the deployment user. Only host changes need sudo.
set -euo pipefail

if (( EUID == 0 )); then
    echo "Run as the deployment user without sudo. The script calls sudo as needed." >&2
    exit 1
fi
deploy_user=$(id -un)

# shellcheck source=/dev/null
source /etc/os-release
if [[ "$ID" != ubuntu || -z "${VERSION_CODENAME:-}" ]]; then
    echo "Docker bootstrap requires Ubuntu with a release codename." >&2
    exit 1
fi

installed() {
    [[ $(dpkg-query -W -f='${db:Status-Status}' "$1" 2>/dev/null) == installed ]]
}

conflicts=()
for package in docker.io docker-doc docker-compose docker-compose-v2 podman-docker containerd runc; do
    if installed "$package"; then
        conflicts+=("$package")
    fi
done
if (( ${#conflicts[@]} )); then
    sudo apt-get remove -y "${conflicts[@]}"
fi

if ! installed ca-certificates || ! installed curl; then
    sudo apt-get update
    sudo apt-get install -y --no-upgrade ca-certificates curl
fi

# Leave an existing installation alone, including its running containers.
missing=()
for package in docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin; do
    if ! installed "$package"; then
        missing+=("$package")
    fi
done
if (( ${#missing[@]} )); then
    workdir=$(mktemp -d)
    trap 'rm -r -- "$workdir"' EXIT
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o "$workdir/docker.asc"
    sudo install -d -m 0755 /etc/apt/keyrings
    sudo install -m 0644 "$workdir/docker.asc" /etc/apt/keyrings/docker.asc

    # Reuse the existing Docker source on partially provisioned VMs.
    if [[ ! -s /etc/apt/sources.list.d/docker.list ]]; then
        cat > "$workdir/docker.sources" <<SOURCES
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $VERSION_CODENAME
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
SOURCES
        sudo install -m 0644 "$workdir/docker.sources" /etc/apt/sources.list.d/docker.sources
    fi
    sudo apt-get update
    sudo apt-get install -y "${missing[@]}"
fi

if ! systemctl is-enabled --quiet docker || ! systemctl is-active --quiet docker; then
    sudo systemctl enable --now docker
fi

memberships=$(id -nG "$deploy_user")
if [[ " $memberships " != *" docker "* ]]; then
    sudo usermod -aG docker "$deploy_user"
    echo "Reconnect over SSH to activate docker group membership for $deploy_user."
fi

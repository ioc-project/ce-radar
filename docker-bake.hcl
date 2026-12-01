#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Builds the two images of this repository: the RADAR service and the detection UI.
#   docker buildx bake                  # both, for the local platform, loaded into the Docker engine
#   docker buildx bake ioc-radar        # the service only
#   docker buildx bake ioc-radar-ui     # the UI only
#   docker buildx bake --print          # show the resolved build without running it
# Release: multi-platform (amd64, arm64), cannot be loaded, use with --push. The service is tagged with
# the version of ioc-radar/pyproject.toml, the UI with that of frontend/package.json. Bake cannot read
# files, so pass the versions:
#   RADAR_VERSION=$(sed -n 's/^version *= *"\(.*\)"/\1/p' ioc-radar/pyproject.toml | head -1) \
#   UI_VERSION=$(jq -r .version frontend/package.json) \
#     IMAGE_REPO=ghcr.io/ioc-project/ docker buildx bake release --push
# Every dependency comes from a public index; the builds need no credentials or secrets.

variable "IMAGE_REPO" {
  # Image name prefix, with the trailing slash: "ghcr.io/ioc-project/". Empty builds local names.
  default = ""
}

variable "TAG" {
  default = "latest"
}

variable "GIT_COMMIT" {
  # The commit the images are built from (logged by the service, shown by the UI, and the revision label).
  # Local: GIT_COMMIT=$(git rev-parse HEAD). The CI workflow passes github.sha.
  default = ""
}

variable "UI_VERSION" {
  # Required by the ioc-radar-ui-release target only, like RADAR_VERSION.
  default = ""
}

variable "RADAR_VERSION" {
  # Required by the release target only (an empty value makes an invalid image name and the build fails).
  default = ""
}

group "default" {
  targets = ["ioc-radar", "ioc-radar-ui"]
}

group "release" {
  targets = ["ioc-radar-release", "ioc-radar-ui-release"]
}

target "_common" {
  labels = {
    "org.opencontainers.image.licenses" = "Apache-2.0"
    "org.opencontainers.image.source"   = "https://github.com/ioc-project/ce-radar"
  }
}

# The service. The context is the repository root so the vendored event schema (ioc-radar/schema/)
# is reachable; the Dockerfile's ignore file is ioc-radar/Dockerfile.dockerignore.
target "ioc-radar" {
  inherits   = ["_common"]
  context    = "."
  dockerfile = "ioc-radar/Dockerfile"
  tags       = ["${IMAGE_REPO}ioc-radar:${TAG}"]
  args = {
    APP_VERSION = RADAR_VERSION
    GIT_COMMIT  = GIT_COMMIT
  }
}

# The detection UI: the context is its own folder (frontend/Dockerfile.dockerignore applies).
target "ioc-radar-ui" {
  inherits   = ["_common"]
  context    = "frontend"
  dockerfile = "Dockerfile"
  tags       = ["${IMAGE_REPO}ioc-radar-ui:${TAG}"]
  args = {
    GIT_COMMIT = GIT_COMMIT
  }
  labels = {
    "org.opencontainers.image.licenses" = "Apache-2.0"
    "org.opencontainers.image.source"   = "https://github.com/ioc-project/ce-radar"
    "org.opencontainers.image.revision" = GIT_COMMIT
  }
}

# Tagged with the pyproject version (0.1.0 -> ioc-radar:0.1.0); TAG does not apply to this image.
target "ioc-radar-release" {
  inherits  = ["ioc-radar"]
  tags      = ["${IMAGE_REPO}ioc-radar:${RADAR_VERSION}"]
  platforms = ["linux/amd64", "linux/arm64"]
}

# Tagged with the version of frontend/package.json; TAG does not apply to this image.
target "ioc-radar-ui-release" {
  inherits  = ["ioc-radar-ui"]
  tags      = ["${IMAGE_REPO}ioc-radar-ui:${UI_VERSION}"]
  platforms = ["linux/amd64", "linux/arm64"]
}

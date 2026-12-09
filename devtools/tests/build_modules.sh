#!/bin/bash
set -e

SCRIPTPATH="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/../../modules" >/dev/null 2>&1 && pwd -P)"

install_and_clean() {
    local path="$1"
    local name="$2"
    local base_path="${3:-$SCRIPTPATH}"  # optional third argument to function

    echo "Installing $base_path/$path"
    if [ "$IS_LOCAL_DEV_TEST_ENVGENE" = "true" ]; then
        echo "IS_LOCAL_DEV_TEST_ENVGENE is true, using uv"
        uv pip install --editable "$base_path/$path" || uv pip install --system --editable "$base_path/$path"
    else
        pip install "$base_path/$path"
    fi

    echo "Removing build trash..."
    rm -rf "$base_path/$path/build" "$base_path/$path/$name.egg-info"
}

if [ "$IS_LOCAL_DEV_TEST_ENVGENE" = "true" ]; then
  echo "Installing in local test mode"
  pip install uv # pip replacer, makes this script run ~2.8x faster
fi
# envgene-* first: the other modules depend on them without a version, so pip must find them installed
install_and_clean "envgene-common" "envgene_common"
install_and_clean "envgene-git" "envgene_git"
install_and_clean "envgene-yaml" "envgene_yaml"
install_and_clean "envgene-api" "envgene_api"
install_and_clean "envgene-models" "envgene_models"
install_and_clean "envgene-crypto" "envgene_crypto"
install_and_clean "envgene-creds" "envgene_creds"
install_and_clean "envgene-instance" "envgene_instance"
install_and_clean "envgene" "envgenehelper"
install_and_clean "artifact-searcher" "artifact_searcher"
install_and_clean "external-cred-provision" "external_cred_provision"
install_and_clean "sbom_generator" "sbom_generator"
install_and_clean "envgene-shared" "envgene_shared"

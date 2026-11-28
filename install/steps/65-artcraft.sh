# Optional ArtCraft apps: installed only when YARCH_ARTCRAFT names them
# ("photocraft,vectorcraft", or "all"; ids are in install/artcraft.apps).
# They are extras from GitHub releases, so a failure here never fails the install.

# The ISO installer (YARCH_USER_ONLY=1) has already done this as root, from packages.
if [[ ${YARCH_USER_ONLY:-0} == 1 ]]; then
    say "done by the system installer: skipping"
    exit 0
fi

apps=${YARCH_ARTCRAFT:-}
if [[ -z $apps || $apps == none ]]; then
    say "no YARCH_ARTCRAFT set: add apps later with 'yarch artcraft add <app>' (yarch artcraft list)"
    exit 0
fi

# shellcheck disable=SC2086  # the list is split on purpose
run "$YARCH_PATH/bin/yarch" artcraft add ${apps//,/ } \
    || warn "some ArtCraft apps were not installed; rerun: yarch artcraft add ${apps//,/ }"

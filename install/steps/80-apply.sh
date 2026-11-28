# Generate the state layer. On a fresh install every existing migration is already
# reflected in the defaults, so they are marked done instead of run.

run "$YARCH_PATH/bin/yarch" migrate --seed
run "$YARCH_PATH/bin/yarch" apply --no-reload

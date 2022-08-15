#!/usr/bin/env bash

generated_dir="${GENERATED_DIR:?}"

for x in \
	data_node/api/v1 \
	data_node/api/v2 \
	vega/api/v1 \
	vega/checkpoint/v1 \
	vega/commands/v1 \
	vega/events/v1 \
	vega/oracles/v1 \
	vega/snapshot/v1 \
	vega/wallet/v1
do
	# from . import XX as XX
	pb_py="$(find "$generated_dir/$x/" -maxdepth 1 -name '*_pb2.py' -o -name '*_pb2_grpc.py' -o -type d | sort | tail -n +2)"
	(
		echo "$pb_py" | while read -r pb ; do
			if test -f "$pb" ; then
				imp="$(basename "${pb//.py/}")"
				echo "from . import $imp as ${imp/_pb2/}"
			elif test -d "$pb" ; then
				imp="$(basename "$pb")"
				echo "from . import $imp"
			else
				echo "# Ignoring: $pb"
			fi
		done
		echo
	) > "$generated_dir/$x/__init__.py"

	# __all__ = [...]
	(
		echo "__all__ = ["
		echo "$pb_py" | while read -r pb ; do
			if test -f "$pb" ; then
				imp="$(basename "${pb//.py/}")"
				echo "    \"${imp/_pb2/}\","
			elif test -d "$pb" ; then
				imp="$(basename "$pb")"
				echo "    \"$imp\","
			else
				echo "# Ignoring: $pb"
			fi
		done
		echo "]"
	) >> "$generated_dir/$x/__init__.py"
done

python3 generate_vega_init.py >"$generated_dir/vega/__init__.py"

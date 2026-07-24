#!/bin/sh
set -e

if [ $# -eq 0 ] || [ "$1" = "monitor" ]; then
  exec musubi monitor
fi

if [ "$1" = "auth" ]; then
  shift
  exec musubi auth "$@"
fi

exec "$@"

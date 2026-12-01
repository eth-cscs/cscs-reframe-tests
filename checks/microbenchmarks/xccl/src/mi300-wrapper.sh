#!/bin/bash -e

# Each MI300A APU is one NUMA node, so with one rank per APU the
# Slurm-assigned cores of local rank N are next to GPU N
export ROCR_VISIBLE_DEVICES=$SLURM_LOCALID

exec "$@"

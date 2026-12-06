#!/bin/bash -eu

# Select the GPU attached to the L3 cache of the cores Slurm assigned to
# this rank (requires the rank to be bound within a single L3, i.e. at
# most 8 cores) and bind memory to the corresponding NUMA node

# gpu id attached to l3 cache
declare -A l3_to_gpu=(
    [0]=4
    [1]=5
    [2]=2
    [3]=3
    [4]=6
    [5]=7
    [6]=0
    [7]=1
)

# get l3 cache of current cpu mask
l3=$(hwloc-calc --physical --intersect L3 $(taskset -p $$ | awk '{print "0x"$6}'))
numanode=$(hwloc-calc --physical --intersect NUMAnode $(taskset -p $$ | awk '{print "0x"$6}'))
ROCR_VISIBLE_DEVICES=${l3_to_gpu[${l3}]}
export ROCR_VISIBLE_DEVICES

exec numactl --membind=$numanode "$@"

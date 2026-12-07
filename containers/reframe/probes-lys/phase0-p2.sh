#!/bin/bash
#
# P2 rerun: nvcr.io image pull from a lys compute node.
# `enroot import` names the .sqsh after the image ref automatically
# (the earlier attempt used an unsupported -o flag).

#SBATCH --job-name=lys-phase0-p2
#SBATCH --time=00:20:00
#SBATCH --nodes=1

cd "${SCRATCH}/reframe/probes" || exit 1
which enroot
enroot import docker://nvcr.io/nvidia/cuda:12.8.1-base-ubuntu24.04
ls -lh *.sqsh 2>&1
echo "P2 DONE"

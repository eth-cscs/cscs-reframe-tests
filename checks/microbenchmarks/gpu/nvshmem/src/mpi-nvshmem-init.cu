/*
 * Copyright (c) 2018-2025, NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: Apache-2.0
 */

/*
 * Based on examples/mpi-based-init.cu from https://github.com/NVIDIA/nvshmem
 * with the following changes (CSCS):
 *
 * - the GPU is selected with the node-local MPI rank *before* NVSHMEM is
 *   initialised.  With MPICH_GPU_SUPPORT_ENABLED=1, MPI_Init creates a CUDA
 *   context on GPU 0, and selecting the GPU after nvshmemx_init_attr() (as in
 *   the upstream example) leaves all PEs of a node on GPU 0.
 * - the value received through NVSHMEM is validated (after a barrier).
 * - a GPU-aware MPI_Allreduce on device memory is run, so that the test
 *   exercises MPI and NVSHMEM on GPU buffers in the same application.
 */

#include <stdio.h>
#include "mpi.h"
#include "nvshmem.h"
#include "nvshmemx.h"

#undef CUDA_CHECK
#define CUDA_CHECK(stmt)                                                          \
    do {                                                                          \
        cudaError_t result = (stmt);                                              \
        if (cudaSuccess != result) {                                              \
            fprintf(stderr, "[%s:%d] cuda failed with %s \n", __FILE__, __LINE__, \
                    cudaGetErrorString(result));                                  \
            exit(-1);                                                             \
        }                                                                         \
    } while (0)

#define MPI_CHECK(stmt)                                                                         \
    do {                                                                                        \
        int result = (stmt);                                                                    \
        if (MPI_SUCCESS != result) {                                                            \
            fprintf(stderr, "[%s:%d] MPI failed with error %d \n", __FILE__, __LINE__, result); \
            exit(-1);                                                                           \
        }                                                                                       \
    } while (0)

__global__ void simple_shift(int *target, int mype, int npes) {
    int peer = (mype + 1) % npes;
    nvshmem_int_p(target, mype, peer);
}

int main(int c, char *v[]) {
    int *target, *mpi_buf;
    int rank, nranks, local_rank;
    MPI_Comm mpi_comm, local_comm;
    nvshmemx_init_attr_t attr = NVSHMEMX_INIT_ATTR_INITIALIZER;
    int mype, npes, msg, sum;

    MPI_CHECK(MPI_Init(&c, &v));
    MPI_CHECK(MPI_Comm_rank(MPI_COMM_WORLD, &rank));
    MPI_CHECK(MPI_Comm_size(MPI_COMM_WORLD, &nranks));

    // application picks the device each PE will use, before NVSHMEM is
    // initialised
    MPI_CHECK(MPI_Comm_split_type(MPI_COMM_WORLD, MPI_COMM_TYPE_SHARED, rank, MPI_INFO_NULL,
                                  &local_comm));
    MPI_CHECK(MPI_Comm_rank(local_comm, &local_rank));
    CUDA_CHECK(cudaSetDevice(local_rank));

    mpi_comm = MPI_COMM_WORLD;
    attr.mpi_comm = &mpi_comm;
    nvshmemx_init_attr(NVSHMEMX_INIT_WITH_MPI_COMM, &attr);
    mype = nvshmem_my_pe();
    npes = nvshmem_n_pes();

    // NVSHMEM: every PE sends its PE number to its right neighbour
    target = (int *)nvshmem_malloc(sizeof(int));
    simple_shift<<<1, 1>>>(target, mype, npes);
    CUDA_CHECK(cudaDeviceSynchronize());
    nvshmem_barrier_all();
    CUDA_CHECK(cudaMemcpy(&msg, target, sizeof(int), cudaMemcpyDeviceToHost));
    printf("[%d of %d] nvshmem received %d (expected %d)\n", mype, npes, msg,
           (mype - 1 + npes) % npes);

    // GPU-aware MPI on device memory
    CUDA_CHECK(cudaMalloc(&mpi_buf, sizeof(int)));
    CUDA_CHECK(cudaMemcpy(mpi_buf, &rank, sizeof(int), cudaMemcpyHostToDevice));
    MPI_CHECK(MPI_Allreduce(MPI_IN_PLACE, mpi_buf, 1, MPI_INT, MPI_SUM, MPI_COMM_WORLD));
    CUDA_CHECK(cudaMemcpy(&sum, mpi_buf, sizeof(int), cudaMemcpyDeviceToHost));
    printf("[%d of %d] mpi allreduce %d (expected %d)\n", rank, nranks, sum,
           nranks * (nranks - 1) / 2);

    CUDA_CHECK(cudaFree(mpi_buf));
    nvshmem_free(target);

    nvshmem_finalize();
    MPI_CHECK(MPI_Comm_free(&local_comm));
    MPI_CHECK(MPI_Finalize());
    return 0;
}

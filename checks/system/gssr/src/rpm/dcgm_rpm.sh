#!/bin/bash

# test1:
which dcgmi

# test2:
export dcgmi_version=$(dcgmi --version |grep version |awk '{print $3}')
shasum /usr/lib64/*dcgm* |sort &> _${dcgmi_version}.rpt
[[ -d /usr/libexec/datacenter-gpu-manager-4 ]] && shasum /usr/libexec/datacenter-gpu-manager-4/*dcgm* |sort &>> _${dcgmi_version}.rpt
diff -s ${dcgmi_version}.ref _${dcgmi_version}.rpt

"""Static metadata for the CSCS vClusters used by the coverage matrix.

This is a deliberately small, hand-maintained table: platforms follow
https://docs.cscs.ch/clusters (HPCP, MLP, CWP) plus MCH, partner and
standalone development systems; `uarch` follows
https://docs.cscs.ch/alps/hardware and the values `uenv` prints in its
image inventory. `tags` are free-form labels such as ``tds`` or
``ochami``. `serves` lists the production clusters a TDS validates (an
empty/absent `serves` means the TDS stands on its own); `clone_of` names
the TDS vCluster a host is a clone of (OpenCHAMI hosts), so the matrix can
show the clone next to its original for comparison. Update the table
when a vCluster is added, re-platformed or decommissioned.
"""

PLATFORMS = {
    "HPCP": "HPC Platform",
    "MLP": "Machine Learning Platform",
    "CWP": "Climate and Weather Platform",
    "MCH": "MeteoSwiss (MCH)",
    "TDS": "TDS / development",
    "Partner": "Partner",
    "Other": "Other",
}

SYSTEMS = {
    "daint": {"platform": "HPCP", "uarch": ["gh200"], "tags": []},
    "eiger": {"platform": "HPCP", "uarch": ["zen2"], "tags": []},
    "starlex": {"platform": "HPCP", "uarch": ["gh200"], "tags": ["tds"],
                "serves": ["daint", "santis", "clariden"]},
    "turnen": {"platform": "HPCP", "uarch": ["gh200"],
               "tags": ["tds", "ochami"], "serves": ["daint"],
               "clone_of": "starlex"},
    "pilatus": {"platform": "HPCP", "uarch": ["zen2"], "tags": ["tds"],
                "serves": ["eiger"]},
    "pfaffen": {"platform": "HPCP", "uarch": ["zen2"],
                "tags": ["tds", "ochami"], "serves": ["eiger"],
                "clone_of": "pilatus"},
    "clariden": {"platform": "MLP", "uarch": ["gh200"], "tags": []},
    "bristen": {"platform": "MLP", "uarch": ["a100"], "tags": []},
    "santis": {"platform": "CWP", "uarch": ["gh200"], "tags": []},
    "balfrin": {"platform": "MCH", "uarch": ["a100", "zen3"], "tags": []},
    "linard": {"platform": "MCH", "uarch": ["a100", "zen3"], "tags": []},
    "tasna": {"platform": "MCH", "uarch": ["a100"], "tags": []},
    "beverin": {"platform": "TDS", "uarch": ["mi200", "mi300"],
                "tags": ["tds"]},
    "lys": {"platform": "TDS", "uarch": ["gh200"], "tags": ["tds"]},
    "wildhorn": {"platform": "TDS", "uarch": ["zen2"],
                 "tags": ["tds"]},
}

UNKNOWN = {"platform": "Other", "uarch": [], "tags": []}


def system_meta(system):
    """Return the metadata entry for a system name (or a safe default)."""
    return SYSTEMS.get(system, UNKNOWN)

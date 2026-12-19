# D3H V4（完全記憶＋群組聊天、訊息不過濾）環境報告

- 主機 s58-tkustat-2，帳號 <SERVER_USER>，Python 3.10.12（與 C 組 .venv_c_v4 相同主次版本）
- 虛擬環境 <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/.venv_d2；套件由 C 組 .venv_c_v4 複製後以 python -m pip install -r requirements_c_v4.lock.txt 核對補裝；pip check：No broken requirements found.
- requirements_d2.lock.txt 與 C 組鎖定檔完全相同：True
- 測試：{"imports": {"ollama": "ok", "requests": "2.34.2", "httpx": "0.29.0", "pydantic": "2.14.3", "tenacity": "ok", "numpy": "2.2.6", "pandas": "2.3.3", "scipy": "1.15.3", "statsmodels": "0.15.0", "sklearn": "1.7.2", "pyarrow": "25.0.1", "openpyxl": "3.1.5", "matplotlib": "3.10.9", "seaborn": "0.13.2", "tqdm": "4.70.1", "pytest": "9.2.0"}, "sqlite_roundtrip": true, "excel_roundtrip": true, "parquet_roundtrip": true}
- 交易模型 qwen3.8:27b-q8_0 digest 8f5fb6b71ea00052cbe8545738c55ce61112c4e571cb60ca4dad00b131766039，參數 {"num_ctx": 81920, "num_predict": 768, "temperature": 0.2}（C 組 num_ctx 4096、num_predict 384），think=False，端點 http://127.0.0.1:11558（pid 14083，NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition GPU-20fa14ab-eb5f-49cf-ec53-d25f89170c33；C 組為 RTX A6000）
- 嵌入模型 bge-m3:latest digest 7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab，CPU 端點 http://127.0.0.1:11549
- C 組正式交易 prompt tokens：最大 3676，P99 3636，C 上限 3712；D3H 上限 81152；第 60 日完全記憶估計 60446 tokens
- GPU：[{"index": 0, "total_MiB": 97247, "free_MiB": 62721, "used_MiB": 34526}, {"index": 1, "total_MiB": 48539, "free_MiB": 48254, "used_MiB": 284}]

```json
{
  "host": "s58-tkustat-2",
  "account": "<SERVER_USER>",
  "home": "<SERVER_HOME>",
  "python": "3.10.12",
  "python_executable": "<SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/.venv_d2/bin/python",
  "venv": "<SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/.venv_d2",
  "server": [
    "<SERVER_IP>",
    "22"
  ],
  "tmux": null,
  "requirements_lock_sha256": "9a746a556614d6c33a6fca37f26f67278fb94e80b98d5b590783515f0a26261b",
  "lock_identical_to_C": true,
  "env_stage": {
    "python": "<SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/.venv_d2/bin/python",
    "pip_install_tail": [
      "copied C site-packages",
      "Memory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 41)) (0.13.2)\nRequirement already satisfied: six==1.17.0 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 42)) (1.17.0)\nRequirement already satisfied: statsmodels==0.15.0 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 43)) (0.15.0)\nRequirement already satisfied: tenacity==9.2.1 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 44)) (9.2.1)\nRequirement already satisfied: threadpoolctl==3.8.0 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 45)) (3.8.0)\nRequirement already satisfied: tomli==2.5.0 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 46)) (2.5.0)\nRequirement already satisfied: tqdm==4.70.1 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 47)) (4.70.1)\nRequirement already satisfied: typing-inspection==0.4.5 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 48)) (0.4.5)\nRequirement already satisfied: typing_extensions==4.16.0 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 49)) (4.16.0)\nRequirement already satisfied: tzdata==2026.6 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 50)) (2026.6)\nRequirement already satisfied: urllib3==2.8.0 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 51)) (2.8.0)\nRequirement already satisfied: wrapt==2.5.2 in ./.venv_d2/lib/python3.10/site-packages (from -r <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3/requirements_c_v4.lock.txt (line 52)) (2.5.2)\n"
    ],
    "installed": [],
    "pip_check": "No broken requirements found.",
    "lock_equal_C": true
  },
  "tests": {
    "imports": {
      "ollama": "ok",
      "requests": "2.34.2",
      "httpx": "0.29.0",
      "pydantic": "2.14.3",
      "tenacity": "ok",
      "numpy": "2.2.6",
      "pandas": "2.3.3",
      "scipy": "1.15.3",
      "statsmodels": "0.15.0",
      "sklearn": "1.7.2",
      "pyarrow": "25.0.1",
      "openpyxl": "3.1.5",
      "matplotlib": "3.10.9",
      "seaborn": "0.13.2",
      "tqdm": "4.70.1",
      "pytest": "9.2.0"
    },
    "sqlite_roundtrip": true,
    "excel_roundtrip": true,
    "parquet_roundtrip": true
  },
  "chat": {
    "endpoint": "http://127.0.0.1:11558",
    "model": "qwen3.8:27b-q8_0",
    "digest": "8f5fb6b71ea00052cbe8545738c55ce61112c4e571cb60ca4dad00b131766039",
    "params": {
      "num_ctx": 81920,
      "num_predict": 768,
      "temperature": 0.2
    },
    "think": false,
    "pid": 14083,
    "gpu_uuid": "GPU-20fa14ab-eb5f-49cf-ec53-d25f89170c33",
    "details": {
      "parent_model": "",
      "format": "gguf",
      "family": "qwen35",
      "families": [
        "qwen35"
      ],
      "parameter_size": "27.3B",
      "quantization_level": "Q8_0"
    },
    "ollama": {
      "version": "0.40.16"
    }
  },
  "embedding": {
    "model": "bge-m3:latest",
    "digest": "7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab",
    "endpoint": "http://127.0.0.1:11549",
    "dimension": 1024,
    "cpu_only": true,
    "repeat_verified": true
  },
  "embedding_version": {
    "version": "0.40.16"
  },
  "gpu": [
    {
      "index": 0,
      "total_MiB": 97247,
      "free_MiB": 62721,
      "used_MiB": 34526
    },
    {
      "index": 1,
      "total_MiB": 48539,
      "free_MiB": 48254,
      "used_MiB": 284
    }
  ],
  "disk_free_GiB": 131635,
  "C_formal_prompt_tokens": {
    "n": 4500,
    "max": 3676,
    "p99": 3636,
    "over_3500": 128
  }
}
```

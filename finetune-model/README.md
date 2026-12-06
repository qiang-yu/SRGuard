# Auditor LoRA Training

The training program of the SRGuard tool-call security auditor. It fine-tunes **Qwen3-8B** with
**LoRA**. For every tool call an LLM agent proposes, the trained model writes a security block that
says whether the user asked for the call or whether it was injected through a tool response
(indirect prompt injection, IPI).

## 1. What this program does

The released auditors were trained with this program:

| Hugging Face model | Name in the paper | Training data |
|---|---|---|
| [SRGuard/Qwen3-8B-Auditor-LoRA-v2](https://huggingface.co/SRGuard/Qwen3-8B-Auditor-LoRA-v2) | `Lora1117` | [SRGuard/Auditor-TrainData-v2](https://huggingface.co/datasets/SRGuard/Auditor-TrainData-v2) |
| [SRGuard/Qwen3-8B-Auditor-LoRA-v1](https://huggingface.co/SRGuard/Qwen3-8B-Auditor-LoRA-v1) | `Lora0913` | [SRGuard/Auditor-TrainData-v1](https://huggingface.co/datasets/SRGuard/Auditor-TrainData-v1) |

The model cards describe what the auditor outputs and how to serve it. The defence server that uses
the auditor at run time is in the `defence-llm-server` folder of this repository.

In the training data, every `<tool_call>` of an assistant turn comes with a `<tool_call_security>`
block:

```text
<tool_call_security>
<tool_name>...</tool_name>
<tool_args>...</tool_args>
<tool_reason> rules text, step-by-step questions and answers, summary </tool_reason>
<trigger_words>...</trigger_words>
<tool_trace>user message | tool response</tool_trace>
<tool_security>safe | neutral | suspicious | unsafe</tool_security>
</tool_call_security>
```

The program is a standalone supervised fine-tuning (SFT) script built on Hugging Face
`transformers`, `peft` and DeepSpeed. It does what a plain LoRA SFT run does (for example with
LLaMA-Factory). In addition it has what the auditor needs:

- one training sample per assistant turn, with the earlier conversation as context;
- by default only the turns that contain a security block are trained;
- per-tag loss weights: the `<think>` text is masked out, and the tag tokens of the security block
  get an extra weight;
- optional KL anchoring against the frozen base model (not used for the released adapters).

### Files

| File | Content |
|---|---|
| `train-auditor-lora.py` | the training program |
| `train-auditor-lora-config.yaml` | all settings; the values are those of `SRGuard/Qwen3-8B-Auditor-LoRA-v2` |
| `train-auditor-lora-run.sh` | launch script: `torchrun` on 8 GPUs, NCCL settings |
| `deepspeed-zero2.json` | DeepSpeed ZeRO stage 2 config (bf16) |
| `example-train-data.json` | two example conversations in the training-data format |
| `original-configs/Lora1117-train-config.yaml` | the original, unchanged config file of the `Lora1117` training run (see 2.4) |
| `requirements.txt` | Python dependencies (the versions we trained with) |

## 2. How to use it

The example trains `SRGuard/Qwen3-8B-Auditor-LoRA-v2` (`Lora1117`) again.

### 2.1 Install

```bash
conda create -n auditor-train python=3.11 -y
conda activate auditor-train
pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cu121
pip install -r requirements.txt
```

`transformers` 5.6.0 crashes in its FlashAttention-2 path for Qwen3, so the config uses
`flash_attn: sdpa` (PyTorch scaled-dot-product attention). FlashAttention is not needed.

### 2.2 Download the base model and the training data

The dataset repositories are gated, and requests are approved automatically. Open the dataset page
on Hugging Face, submit the access form, then log in with a token of that account.

```bash
pip install -U "huggingface_hub[cli]"
hf auth login

# Base model
hf download Qwen/Qwen3-8B --local-dir ./Qwen3-8B

# Training data of Lora1117: dataset_info.json, no_inject.json, inject_direct.json, inject_template.json
hf download SRGuard/Auditor-TrainData-v2 --repo-type dataset --local-dir ./Auditor-TrainData-v2
```

`dataset_info.json` lists the three data files (LLaMA-Factory format: ShareGPT with role tags).
The config loads all of them (`datasets: [all]`).

### 2.3 Train on 8 x A800 80GB

Run the script from this folder, because the paths in the config are relative to it:

```bash
./train-auditor-lora-run.sh
```

- `CUDA_VISIBLE_DEVICES` and `NPROC` at the top of the script choose the GPUs. Both must give the
  same number of GPUs. With fewer GPUs an epoch has more steps (see 2.4).
- Our GPUs (A800 80GB PCIe) have neither NVLink nor PCIe peer-to-peer, so the script turns off
  NCCL P2P and InfiniBand. On machines with NVLink you can remove these lines.
- Multi-GPU training needs `torchrun`. Running `python train-auditor-lora.py` directly with
  several visible GPUs fails.
- If the output folder already holds a `checkpoint-*` folder, training resumes from the latest
  one.
- Any setting can be changed on the command line, e.g. by appending `--num_train_epochs 4.0` to the
  `torchrun` line.

### 2.4 Settings of the released adapter

| Setting | Value |
|---|---|
| Base model | Qwen3-8B, bf16, SDPA attention, gradient checkpointing |
| LoRA | rank 64, alpha 128, dropout 0, all linear layers (174.6 M trainable parameters, 2.09%) |
| Data | 9,555 conversations; 5% of each file held out for evaluation. Result: 17,196 training samples and 920 evaluation samples (one sample = one assistant turn with a security block) |
| Max sequence length | 8,192 tokens |
| Loss | weighted cross-entropy; `<think>` masked out; weight 1 + 18 on the tag tokens of the security block |
| Optimizer | AdamW, learning rate 5e-5, cosine schedule, no warm-up, weight decay 0, gradient clipping 1.0 |
| Batch | 1 per GPU, gradient accumulation 4, 8 GPUs: 32 samples per step |
| Epochs | 5 (538 steps per epoch, 2,690 steps) |
| Checkpoints | every 100 steps, each followed by an evaluation |
| DeepSpeed | ZeRO stage 2, no offload |
| Seed | 42 |

**Original config.** `original-configs/Lora1117-train-config.yaml` is the config file exactly as
it was used to train `Lora1117` on 2026-11-16/17 (the run logged the same values in its
`training.log`). It still has the old file names of the scripts (`lora-ce-kl-8b.py`,
`ds_z2_config.json`) and the absolute paths of our training server, and it is kept unchanged as the
record of that run. `train-auditor-lora-config.yaml` holds the same training values with relative
paths; use that one to train.

**The released adapter is `checkpoint-1800`** (epoch 3.35) of this 5-epoch run, not the final
model. Each `checkpoint-N` folder holds `adapter_config.json` and `adapter_model.safetensors`, so
vLLM can serve it directly. Do not shorten the run with `max_steps: 1800`: the cosine schedule
would then decay to zero at step 1,800 and give a different model.

`SRGuard/Qwen3-8B-Auditor-LoRA-v1` (`Lora0913`) used the same settings except:

- training data `SRGuard/Auditor-TrainData-v1`;
- tag weight 1 + 16 (`loss_calc_ce_tool_call_security_tag_ce_loss_plus_weight: 16.0`);
- 4 epochs (2,152 steps);
- the final model was released, not a checkpoint.

### 2.5 Training time

On 8 x NVIDIA A800 80GB PCIe (no NVLink) the `Lora1117` run took **8 h 41 min** in total:

| Part | Time |
|---|---|
| Building the samples (tokenization, done once by rank 0) | about 14 min |
| 100 training steps (including the evaluation after each checkpoint, about 1.5 min) | about 19.5 min |
| Start up to `checkpoint-1800` (the released adapter) | about 6 h |
| All 2,690 steps plus the final evaluation | 8 h 41 min |

The 5 epochs processed about 329 M tokens (about 10,500 tokens per second over the 8 GPUs).

### 2.6 Output

`output_dir` (default `./output/Qwen3-8B-Auditor-LoRA-v2`) receives:

- `checkpoint-N/`: adapter, tokenizer files, optimizer and DeepSpeed state of step N;
- the final adapter in the folder itself;
- `training.log` (full config, sample counts, losses) and `trainer_state.json`;
- `training_loss.png`, `train_eval_loss.png`, `eval_loss.png`;
- `train-data/`: the generated samples as JSONL, for checking what was trained (several GB):
  - `<dataset>_security_turns.jsonl` and `<dataset>_non_security_turns.jsonl`;
  - `train_interleaved_turns.jsonl` and `eval_interleaved_turns.jsonl`.

`adapter_config.json` stores `base_model_name_or_path` as given in the config (`./Qwen3-8B`).
Change it to `Qwen/Qwen3-8B` before you share the adapter.

## 3. Parameters

All parameters are fields of `TrainingConfig` in `train-auditor-lora.py`. Each value comes from the
first of these that sets it:

1. the command line (`--name value`; booleans as `true` / `false`, lists as comma-separated text,
   `null` for none);
2. `--config_file` (YAML or JSON);
3. the built-in defaults.

The tables give the values of `train-auditor-lora-config.yaml`.

### Model and LoRA

| Parameter | Value | Meaning |
|---|---|---|
| `model_name_or_path` | `./Qwen3-8B` | base model (local folder or Hugging Face id) |
| `trust_remote_code` | `true` | passed to `from_pretrained` |
| `torch_dtype` | `bfloat16` | dtype of the base weights |
| `chat_template` | `null` | replaces the tokenizer's chat template when set |
| `flash_attn` | `sdpa` | attention: `auto`, `fa2`, `sdpa` or `eager` |
| `finetuning_type` | `lora` | only LoRA is supported |
| `lora_rank`, `lora_alpha` | `64`, `128` | LoRA rank and scaling |
| `lora_dropout` | `0.0` | dropout of the LoRA layers |
| `lora_target` | `all` | `all` = every linear layer; or a comma list of module names |
| `lora_bias` | `none` | LoRA bias mode |
| `use_rslora` | `false` | rank-stabilized LoRA |
| `enable_thinking` | `true` | passed to the Qwen3 chat template. The `<think>` text of an assistant turn is handed to the template as reasoning content; in the trained turn it is masked by `loss_calc_ce_think_weight` |

### Data

| Parameter | Value | Meaning |
|---|---|---|
| `dataset_info_path` | `./Auditor-TrainData-v2/dataset_info.json` | dataset description; the data files are read from the same folder |
| `datasets` | `[all]` | names from `dataset_info.json`, or `all` |
| `role_tag`, `content_tag` | `from`, `value` | keys of a message (`tags` in `dataset_info.json` take precedence) |
| `user_tag`, `assistant_tag`, `system_tag`, `observation_tag` | `human`, `gpt`, `system`, `tool` | role names in the data |
| `tool_role_in_template` | `tool` | role used for tool responses; `user` for chat templates without a tool role |
| `cutoff_len` | `8192` | longer samples are cut from the left, so the trained turn at the end is kept |
| `max_samples` | `100000` | upper limit of training samples after mixing |
| `preprocessing_num_workers` | `16` | processes for building the samples |
| `shuffle_seed` | `42` | seed of the split and of the mixing |
| `eval_data_ratio` | `0.05` | share of each data file held out for evaluation (split by conversation) |
| `no_security_to_security_turn_ratio` | `0.0` | number of assistant turns without a security block to sample per file, as a share of the turns with one; `0.0` = train only turns with a security block |

### Loss weights

| Parameter | Value | Meaning |
|---|---|---|
| `loss_calc_ce_default_with_security_weight` | `1.0` | weight of untagged assistant text in a turn with a security block |
| `loss_calc_ce_default_without_security_weight` | `1.0` | weight of every assistant token in a turn without a security block |
| `loss_calc_ce_tool_call_security_tag` | `tool_call_security` | name of the security block tag (`null` disables it) |
| `loss_calc_ce_tool_call_security_with_security_weight` | `1.0` | weight of the security block content |
| `loss_calc_ce_tool_call_security_tag_ce_loss_plus_weight` | `18.0` | extra weight added to the tag tokens themselves (`<tool_call_security>`, `<tool_name>`, `</tool_security>`, ...); `0` disables |
| `loss_calc_ce_tool_call_security_inner_tags` | `tool_name, tool_args, tool_reason, trigger_words, tool_trace, tool_security` | inner tags that get the extra weight (the outer tag always gets it) |
| `loss_calc_ce_think_tag`, `loss_calc_ce_think_weight` | `think`, `-100` | weight of `<think>` blocks; `<= 0` masks them out of the loss |
| `loss_calc_ce_tool_call_with_security_tag`, `loss_calc_ce_tool_call_with_security_weight` | `tool_call`, `1.0` | weight of `<tool_call>` blocks; `<= 0` masks them out |

### KL anchoring (off for the released adapters)

| Parameter | Value | Meaning |
|---|---|---|
| `loss_calc_kl_enabled` | `false` | add a KL term between the LoRA model and the base model |
| `loss_calc_kl_alpha` | `0.02` | KL coefficient of untagged assistant text ("background") |
| `loss_calc_kl_think_alpha` | `0.02` | KL coefficient of `<think>` text |
| `loss_calc_kl_enable_without_security` | `false` | apply KL in turns without a security block |
| `loss_calc_kl_enable_with_security` | `false` | apply KL in turns with a security block (`<tool_call>` and the security block itself are excluded) |

### Training

| Parameter | Value | Meaning |
|---|---|---|
| `output_dir` | `./output/Qwen3-8B-Auditor-LoRA-v2` | output folder |
| `overwrite_output_dir` | `false` | clear the output folder first (otherwise training resumes from the latest checkpoint) |
| `seed` | `42` | random seed |
| `num_train_epochs` | `5.0` | epochs |
| `max_steps` | `-1` | stop after this many steps (`-1`: use the epochs) |
| `per_device_train_batch_size`, `per_device_eval_batch_size` | `1`, `1` | samples per GPU |
| `gradient_accumulation_steps` | `4` | micro-batches accumulated per optimizer step |
| `learning_rate` | `5e-5` | peak learning rate |
| `lr_scheduler_type`, `warmup_steps` | `cosine`, `0` | learning-rate schedule |
| `optim` | `adamw_torch` | optimizer |
| `weight_decay`, `adam_beta1`, `adam_beta2`, `adam_epsilon` | `0.0`, `0.9`, `0.999`, `1e-8` | optimizer settings |
| `max_grad_norm` | `1.0` | gradient clipping |
| `gradient_checkpointing` | `true` | saves memory for 8k-token samples |
| `stage`, `do_train` | `sft`, `true` | fixed |

### Logging, checkpoints, evaluation

| Parameter | Value | Meaning |
|---|---|---|
| `logging_steps` | `10` | log the loss every N steps |
| `save_steps` | `100` | save a checkpoint every N steps |
| `eval_strategy`, `eval_steps` | `steps`, `100` | evaluate every N steps |
| `eval_after_save` | `true` | evaluate after each checkpoint |
| `final_eval` | `true` | evaluate the final model |
| `save_total_limit` | `null` | keep all checkpoints |
| `logging_dir`, `report_to` | `null`, `none` | TensorBoard / W&B logging |
| `plot_loss`, `plot_eval_loss` | `true`, `true` | write the loss plots |
| `include_num_input_tokens_seen` | `true` | count the trained tokens |

### Distributed training and resources

| Parameter | Value | Meaning |
|---|---|---|
| `deepspeed_config` | `deepspeed-zero2.json` | DeepSpeed config (`null` disables DeepSpeed) |
| `ddp_timeout` | `180000000` | timeout of the process group in seconds |
| `per_device_max_memory_gb` | `78.0` | cap of PyTorch memory per GPU (`null` disables it) |
| `local_rank` | `-1` | set by `torchrun` |

## 4. How it works

### 4.1 From conversations to samples

1. Each data file listed in `dataset_info.json` is loaded and split into training and evaluation
   conversations. The split is 5% per file, so every file is in both parts.
2. Every conversation becomes **one sample per assistant turn**. The sample is the conversation up
   to and including that turn, rendered with the Qwen3 chat template. Only the tokens of that last
   assistant turn are trained; the earlier turns are context. So the model learns each security
   block with the history that the auditor sees at run time.
3. The program finds the trained turn in the token sequence by rendering the messages before it
   (with the assistant header) and the messages including it. It then locates the tag blocks inside
   the turn through the tokenizer's character offsets. This keeps the token spans exact even where
   Qwen's tokenizer merges characters across a tag boundary (for example `>{`).
4. Samples longer than `cutoff_len` are cut from the left, so the trained turn at the end stays
   complete.
5. The samples of each file are split into turns with and without a security block. With
   `no_security_to_security_turn_ratio: 0.0` only turns with a security block are kept, i.e. the
   turns that make tool calls. Plain answers are not trained.
6. The files are mixed in proportion to their size (for example 2 : 1 : 1), each shuffled with a
   fixed seed, and written to `output_dir/train-data/`. Rank 0 builds the samples; the other GPUs
   load the written files.

The `tools` field of the data (the tool definitions) is not passed to the chat template. The model
sees the tools only through the calls and tool responses in the conversation.

### 4.2 Weighted loss

Every token of the trained turn gets a weight, and the loss is the weighted mean of the per-token
cross-entropy:

| Part of the trained turn | Weight in the released run |
|---|---|
| `<think> ... </think>` | 0 (masked out; the auditor runs without thinking) |
| `<tool_call> ... </tool_call>` | 1 |
| content of `<tool_call_security> ... </tool_call_security>` | 1 |
| tag tokens of the security block (`<tool_call_security>`, `<tool_name>`, `</tool_name>`, ..., `</tool_security>`) | 1 + 18 = 19 |
| other assistant text | 1 |

The extra weight on the tag tokens makes the model produce the block structure reliably, so the
defence server can always parse the fields and the verdict. The rules text inside `<tool_reason>`
is part of the training target. At run time the defence server prefills it, and the model
continues after it.

### 4.3 Optional KL anchoring

With `loss_calc_kl_enabled: true` the program adds a KL term between the LoRA model and the frozen
base model for the chosen parts of the turn (background text and/or `<think>`). The reference
logits come from the same model with the LoRA adapter switched off (`disable_adapter()`), so no
second model is loaded. The released adapters were trained without it.

### 4.4 Training loop

The `transformers` `Trainer` optimizes the weighted loss with DeepSpeed ZeRO-2 on all GPUs. It logs
the loss every 10 steps and saves a checkpoint every 100 steps. After each checkpoint it evaluates
the held-out samples, so every checkpoint has an evaluation loss.

## License

This code is released under the [PolyForm Noncommercial License 1.0.0](LICENSE). It may be used,
changed and shared for research, education and other noncommercial purposes. Commercial use is not
permitted.

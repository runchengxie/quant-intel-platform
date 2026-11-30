# 站点内容增量传输 v1

[English page](site-content-transfers.md)

增量传输仅发送目标完整包中、指定完整基包未包含的内容哈希。还原结果与原始 v1
目标 ZIP 和 receipt 字节完全一致。[完整内容包](site-content-bundles.zh-CN.md)
仍是发布和回滚依据。本工具不进行网络写入。

先安装目标生产者的固定 Git revision，再使用仓库外路径：

```bash
market-pack-site-transfer \
  --base "$BASE_ZIP" --base-sha256 "$BASE_SHA256" \
  --target "$TARGET_ZIP" --target-sha256 "$TARGET_SHA256" \
  --expected-producer-revision "$PRODUCER_REVISION" \
  --output "$TRANSFER_ZIP" --receipt "$TRANSFER_RECEIPT"
market-inspect-site-transfer \
  --transfer "$TRANSFER_ZIP" --transfer-sha256 "$TRANSFER_SHA256" \
  --expected-producer-revision "$PRODUCER_REVISION"
market-materialize-site-transfer \
  --base "$BASE_ZIP" --base-sha256 "$BASE_SHA256" \
  --transfer "$TRANSFER_ZIP" --transfer-sha256 "$TRANSFER_SHA256" \
  --expected-producer-revision "$PRODUCER_REVISION" \
  --output "$MATERIALIZED_ZIP" --receipt "$TARGET_RECEIPT"
```

输出和 receipt 路径必须尚不存在，且不得与输入或彼此重叠。inspect 输出一行规范
JSON 信封；pack/materialize 输出各自的 JSON receipt。receipt 使用规范 UTF-8 JSON
并以一个换行结束。

信封仅包含 `schema_version`（`market_intel.site_content_transfer.v1`）、
`base_archive_sha256`、`target_archive_sha256`、原始完整 `target_manifest`、
原始完整 `target_receipt` 和按哈希排序、去重的 `payloads`（`sha256`、`bytes`）。
manifest 保留全部目标路径、长度、哈希、生产者身份和创建时间。

ZIP 依次包含 `manifest.json` 和按哈希排序的 `blobs/<sha256>`。多路径共用的内容只发送
一次；改名按哈希复用；删除体现为目标完整清单中不再出现；同名内容变化需新哈希。
零变化传输不含 blob。拒绝基包已有的冗余 blob 和目标未引用的 blob；不支持无限增量链
或全历史缓存。

传输 receipt 为 `market_intel.site_content_transfer_receipt.v1`，字段包括
`schema_version`、`transfer_sha256`、`base_archive_sha256`、
`target_archive_sha256`、`bundle_id`、`producer_revision`。它不替代原始目标 receipt。
[公开 Schema](https://github.com/runchengxie/quant-intel-platform/blob/main/schemas/public/site_content_transfer.v1.schema.json)。

基包哈希必须来自可信发布上下文。基包原生产者身份仅作为结构验证数据，不触发安装或
执行其他版本。目标必须匹配已安装 VCS 生产者的实测身份。两个完整输入均通过规范 ZIP、
哈希和公开内容语义校验；还原结果在发布输出前再次通过语义校验与目标完整 ZIP 哈希核对。
单独 inspect 仅验证信封和 blob，不能证明基包可用或完整目标符合语义要求。

传输 ZIP 沿用完整包的确定性 ZIP_STORED 元数据。上限为传输包 70 MiB、信封 6 MiB、
4096 个 blob、单 blob 16 MiB、展开 blob 总量 256 MiB；完整包自身上限仍生效。
重复 JSON 键/成员、路径穿越、不安全元数据、压缩炸弹、未索引或尾随字节、错误/缺失基包
以及目标哈希不符均拒绝。

Pages/Deploy 负责不可变远端基包引用、预期父版本绑定、Release 持久化和最终接纳。
部署前必须持久化并远端验证原始完整 ZIP 和 receipt；部署失败不能成为新父版本。
完整上传回退必须显式选择。本契约不启用生产，也不授权替换历史 receipt。

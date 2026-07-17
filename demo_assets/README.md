# 演示素材边界

`public/` 下的 JPEG 均由 `scripts/generate_public_demo_assets.py` 生成，只包含几何图形、英文标签和固定测试时间，不来自用户相册，也不包含真实人物、地点或账号信息。`manifest.json` 记录当前产物的生成来源、尺寸、时间和 SHA-256；跨 Pillow/字体版本重新生成后应以新 manifest 为准，不宣称跨平台字节完全一致。

重新生成并校验：

```bash
.venv/bin/python scripts/generate_public_demo_assets.py
.venv/bin/python scripts/check_day20_release.py
```

Mock 模式只用这些素材验证 `Asset → Event → Timeline → Diary → Memory` 工程链路，不代表模型理解了图像内容。真实模型视觉质量必须引用独立、可审计的评测结果。

`demo_assets/` 根目录中的其他文件默认被 `.gitignore` 排除：除非来源、授权和隐私状态已登记，不得进入公开演示、录屏或提交。

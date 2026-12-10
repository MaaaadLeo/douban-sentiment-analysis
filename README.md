# Douban Review Lens · 豆瓣影评分析

在 Netflix 影片详情页查看豆瓣评分、短评好评率和关键词词云，也可以在本地网页搜索影片，查看情感分布和评论主题。项目从长春理工大学期间的文本分析练习扩展而来，早期代码保留在原位置。

## 快速开始 · v0.5.3 macOS 测试版

1. 安装 Python 3 和 Google Chrome，下载或克隆仓库，进入 [DoubanReviewLens](DoubanReviewLens/)。
2. 运行 `bash start.command`。首次运行可能需要联网安装依赖。使用期间保持服务运行。
3. 打开 [本地分析页](http://127.0.0.1:8767/) 搜索片名并确认条目。
4. 如需 Netflix 集成，在 `chrome://extensions` 开启开发者模式，选择「加载已解压的扩展程序」，选中 [chrome](DoubanReviewLens/chrome/) 文件夹，刷新 Netflix 并打开影片详情。

## 如何解读结果

- **豆瓣评分**来自影片条目。**好评率**是 SnowNLP 判为正面的短评数占本次全部有效短评的比例，分母包含中性评价。热门短评可能有选择偏差。
- 本机 FastAPI 服务通过无界面 Chrome 按需读取公开短评，每次最多分析 100 条去重样本。访问限制可能导致样本不足或查询失败。
- 繁体译名匹配会结合别名、英文标题和豆瓣候选。遇到同名或分季作品，请核对年份和季数，也可手动输入豆瓣条目链接。
- 在应用目录运行 `python3 -m unittest test_resolver` 检查片名匹配逻辑。测试需使用已安装依赖的 Python 环境。

详见[安装与使用说明](DoubanReviewLens/README.md)。


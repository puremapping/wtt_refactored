# 出处与第三方素材署名台账（013 / T031）

> 冻结时间：2026-12-29 · 对应任务：T031（Phase 6 Polish）/ `specs/013-two-repo-integration/dispatches/T-P2.md`
> 性质：**只读核对与登记**，不移植任何真实资产、不改业务代码与两仓文件。
> 核对对象：B 仓 `D:\fs\workspace\projects\WhereToTravel`（v2.2.1，`89ca8d2`）的 `data/photos.json`、`docs/视觉素材.md`、`docs/THIRD-PARTY-NOTICES.txt`、`public/`、`docs/地点资料索引.md`；A 仓 `specs/013-two-repo-integration/research.md` R7/R10、`data-model.md` §8、`spec.md` FR-016、`baseline-snapshot.md` §2 R10 及 `app/services/evidence.py` T-U3A 台账实现。

## 0. 结论与授权总原则

- **许可分布核对通过**：B 仓 `data/photos.json` 共 38 条照片，按 `research.md` R10 口径为 **23 CC BY-SA / 13 CC BY / 2 CC0**，与 `docs/视觉素材.md` 38 行表格及 `baseline-snapshot.md` §2 R10 逐条一致（文件名、作者、许可三项逐条相符）。
- **授权结论**：两仓均无项目级 `LICENSE`；除 A 仓合成演示占位外，下表全部真实照片、底图（含地图数据库）、原创主视觉、字体、网页图标/运行时组件与跨仓代码，在未获权利人确认授权与署名口径前**一律标「未授权，不接入」**。A 仓仅用合成数据验证，不接入真实照片/底图/字体/视频内容与跨仓代码。
- **字段口径**：与 `data-model.md` §8「地图与视频外链.license_note」及 `app/services/evidence.py:848,1164-1180`（`ATTRIBUTION_MARKERS = ("作者", "原图", "许可版本", "改动说明")`）一致，逐条保留「作者 / 原图 / 许可版本 / 改动说明 / 授权状态」。
- **视频边界**：按 `research.md` R10，视频仅作外链入口（主观体验类素材），不抓取平台内容、不嵌播放、不落库；当前 A 仓仅 2 条 `example.invalid` 合成演示外链，真实平台视频条目未授权不接入。

### 许可分布校验（对应 R10）

| 许可族 | 版本明细 | 条数 | R10 期望 | 结论 |
|---|---|---:|---:|---|
| CC BY-SA | 2.0×3 + 3.0×7 + 4.0×13 | 23 | 23 | 一致 |
| CC BY | 2.0×7 + 3.0×5 + 4.0×1 | 13 | 13 | 一致 |
| CC0 | 1.0×2 | 2 | 2 | 一致 |
| **合计** | **38**（`data/photos.json` 键数 = `public/images/*.webp` 数 = `docs/视觉素材.md` 署名行数） | **38** | **38** | **一致** |

## 1. 实景照片逐条台账（38 条，Wikimedia Commons）

改动说明通用口径（源自 `docs/视觉素材.md:21`、`src/overlays.tsx:759`）：B 仓对原图做了适用于网页的**尺寸调整、WebP 压缩与版面裁切（转码并适配画幅）**，保留原署名与链接，CC BY-SA 派生图片沿用相同方式共享；**A 仓未改动、未接入**。下表逐条重复列明，确保单行自洽。

| # | 键 | 去处 / 画面 | 作者 | 原图（文件名与 Commons 文件页） | 许可版本（条款） | 改动说明 | 授权状态 |
|---:|---|---|---|---|---|---|---|
| 1 | `moon` | 小月河·蓟门桥 / 小月河沿岸 | rheins | [小月河 - Xiaoyue River - 2015.09 - panoramio.jpg](https://commons.wikimedia.org/wiki/File:%E5%B0%8F%E6%9C%88%E6%B2%B3_-_Xiaoyue_River_-_2015.09_-_panoramio.jpg) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 2 | `bamboo` | 紫竹院公园 / 紫竹院园内 | PhotoBobil | [Bambootreepic2.jpg](https://commons.wikimedia.org/wiki/File:Bambootreepic2.jpg) | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 3 | `canal` | 南长河·紫竹院段 / 附近的紫竹院水岸 | Berling Family | [Bamboopic5.jpg](https://commons.wikimedia.org/wiki/File:Bamboopic5.jpg) | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 4 | `library` | 国家图书馆·总馆北区 / 国家图书馆阅览空间 | IQRemix from Canada | [National Library of China - Beijing - 2013 (16359392581).jpg](https://commons.wikimedia.org/wiki/File:National_Library_of_China_-_Beijing_-_2013_(16359392581).jpg) | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 5 | `lake` | 颐和园·西堤玉带桥 / 颐和园玉带桥 | Colin Capelle | [Yudai Bridge in Summer Palace, Beijing.jpg](https://commons.wikimedia.org/wiki/File:Yudai_Bridge_in_Summer_Palace,_Beijing.jpg) | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 6 | `yuan` | 圆明园·长春园 / 圆明园遗址 | 颐园新居 | [Yuanmingyuan Ruins of Dashuifa 20120715.JPG](https://commons.wikimedia.org/wiki/File:Yuanmingyuan_Ruins_of_Dashuifa_20120715.JPG) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 7 | `yuyuan` | 玉渊潭公园 / 玉渊潭公园全景 | Wpcpey | [Yuyuantan Park 2010.jpg](https://commons.wikimedia.org/wiki/File:Yuyuantan_Park_2010.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 8 | `xi` | 什刹海·后海北沿 / 什刹海水岸 | chinogypsie | [Beijinglakeview.jpg](https://commons.wikimedia.org/wiki/File:Beijinglakeview.jpg) | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 9 | `west` | 什刹海·西海 / 什刹海一带的水岸 | Anagoria | [2016-09-11 Shichahai Beijing anagoria 10.jpg](https://commons.wikimedia.org/wiki/File:2016-09-11_Shichahai_Beijing_anagoria_10.jpg) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 10 | `beihai` | 北海公园·五龙亭 / 北海公园白塔 | xiquinhosilva | [Beihai Park 65402.jpg](https://commons.wikimedia.org/wiki/File:Beihai_Park_65402.jpg) | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 11 | `tao` | 陶然亭公园 / 陶然亭公园园内 | Yeti-Hunter | [Taoranting Park 1.jpg](https://commons.wikimedia.org/wiki/File:Taoranting_Park_1.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 12 | `cap` | 首都博物馆 / 首都博物馆 | PENG Yanan ( Neo-Jay / 鸟甲 ) | [Capital Museum in Beijing.jpg](https://commons.wikimedia.org/wiki/File:Capital_Museum_in_Beijing.jpg) | [CC BY-SA 3.0](http://creativecommons.org/licenses/by-sa/3.0/) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 13 | `gulou` | 钟鼓楼广场 / 北京鼓楼 | Toadspike | [Beijing Drum Tower.jpg](https://commons.wikimedia.org/wiki/File:Beijing_Drum_Tower.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 14 | `ditan` | 地坛公园·古柏林 / 地坛公园 | Ivan Walsh | [Beijing Temple of Earth pic 1.jpg](https://commons.wikimedia.org/wiki/File:Beijing_Temple_of_Earth_pic_1.jpg) | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 15 | `imperial` | 国子监街 / 国子监一带 | sjiong | [Beijingguozijianpic.jpg](https://commons.wikimedia.org/wiki/File:Beijingguozijianpic.jpg) | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 16 | `jingshan` | 景山公园·万春亭 / 景山园内 | RThiele | [Pagode im Jingshan Park.jpg](https://commons.wikimedia.org/wiki/File:Pagode_im_Jingshan_Park.jpg) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 17 | `art` | 中国美术馆 / 中国美术馆展厅旧照 | Cygnus78 | [BeijingNationalArtMuseumofChina1.jpg](https://commons.wikimedia.org/wiki/File:BeijingNationalArtMuseumofChina1.jpg) | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 18 | `qian` | 前门·鲜鱼口 / 前门一带 | © Vyacheslav Argenberg, VascoPlanet.com | [Qianmen 14 april 2010.jpg](https://commons.wikimedia.org/wiki/File:Qianmen_14_april_2010.jpg) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 19 | `heaven` | 天坛公园·古柏道 / 天坛公园建筑 | xiquinhosilva | [Temple of Heaven (54391778383).jpg](https://commons.wikimedia.org/wiki/File:Temple_of_Heaven_(54391778383).jpg) | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 20 | `river` | 亮马河·燕莎桥 / 亮马河沿线 | Renek78 | [Liangma River in 2026.jpg](https://commons.wikimedia.org/wiki/File:Liangma_River_in_2026.jpg) | [CC0](http://creativecommons.org/publicdomain/zero/1.0/deed.en) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 21 | `olympic` | 奥森南园·奥海 / 奥林匹克森林公园 | 颜邯 | [Olympic Forest Park and the Observation Tower in summer, Beijing, Jun 2016.jpg](https://commons.wikimedia.org/wiki/File:Olympic_Forest_Park_and_the_Observation_Tower_in_summer,_Beijing,_Jun_2016.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 22 | `chaoyang` | 朝阳公园·西岸 / 朝阳公园湖面 | EditQ | [Chaoyang Park, Beijing 4.jpg](https://commons.wikimedia.org/wiki/File:Chaoyang_Park,_Beijing_4.jpg) | [CC0](http://creativecommons.org/publicdomain/zero/1.0/deed.en) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 23 | `zone` | 798艺术区 / 798艺术区街景 | Johndhackensacker3d | [798ArtZone2009.jpg](https://commons.wikimedia.org/wiki/File:798ArtZone2009.jpg) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 24 | `yang` | 杨梅竹斜街 / 斜街街景 | N509FZ | [Yangmeizhu Xiejie (20240210151543).jpg](https://commons.wikimedia.org/wiki/File:Yangmeizhu_Xiejie_(20240210151543).jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 25 | `wudaoying` | 五道营胡同 / 五道营街巷 | Andrzej Otrębski | [Beijing hutong Wudaoying 1.jpg](https://commons.wikimedia.org/wiki/File:Beijing_hutong_Wudaoying_1.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 26 | `ritan` | 日坛公园 / 日坛西天门 | Dirrival | [West Holy Gate (Temple of the Sun).JPG](https://commons.wikimedia.org/wiki/File:West_Holy_Gate_(Temple_of_the_Sun).JPG) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 27 | `hdpark` | 海淀公园 / 海淀公园草木 | 钉钉 | [Haidian Park 3.jpg](https://commons.wikimedia.org/wiki/File:Haidian_Park_3.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 28 | `tuanjie` | 团结湖公园 / 团结湖水岸 | Tiger@西北 | [北京团结湖公园 - panoramio - Tiger@西北 (1).jpg](https://commons.wikimedia.org/wiki/File:%E5%8C%97%E4%BA%AC%E5%9B%A2%E7%BB%93%E6%B9%96%E5%85%AC%E5%9B%AD_-_panoramio_-_Tiger@%E8%A5%BF%E5%8C%97_(1).jpg) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 29 | `natural` | 国家自然博物馆 / 博物馆外观（历史照片） | Bjoertvedt | [Exterior IMG 5130 Beijing Museum of Natural History.jpg](https://commons.wikimedia.org/wiki/File:Exterior_IMG_5130_Beijing_Museum_of_Natural_History.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 30 | `shahe` | 沙河水库·观鸟公园 / 沙河水库水面（周边景观） | Bjoertvedt | [Beijing Changping IMG 6006 Wenyu-Nansha River - Shahe Reservoir.jpg](https://commons.wikimedia.org/wiki/File:Beijing_Changping_IMG_6006_Wenyu-Nansha_River_-_Shahe_Reservoir.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 31 | `shuang` | 双秀公园 / 翠石园旧影 | rheins | [翠石园 - Green Stone Garden - 2011.05 - panoramio.jpg](https://commons.wikimedia.org/wiki/File:%E7%BF%A0%E7%9F%B3%E5%9B%AD_-_Green_Stone_Garden_-_2011.05_-_panoramio.jpg) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 32 | `rending` | 人定湖公园 / 人定湖湖面旧影 | rheins | [人定湖公园 - Rendinghu Park - 2011.05 - panoramio.jpg](https://commons.wikimedia.org/wiki/File:%E4%BA%BA%E5%AE%9A%E6%B9%96%E5%85%AC%E5%9B%AD_-_Rendinghu_Park_-_2011.05_-_panoramio.jpg) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 33 | `haitang` | 元大都城垣遗址公园·海棠花溪 / 北土城海棠旧影（花期） | Tiger@西北 | [北土城海棠花溪 - panoramio (3).jpg](https://commons.wikimedia.org/wiki/File:%E5%8C%97%E5%9C%9F%E5%9F%8E%E6%B5%B7%E6%A3%A0%E8%8A%B1%E6%BA%AA_-_panoramio_%283%29.jpg) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 34 | `stone` | 北京石刻艺术博物馆·五塔寺 / 馆内碑刻 | 三猎 | [北京石刻艺术博物馆 石碑群.jpg](https://commons.wikimedia.org/wiki/File:%E5%8C%97%E4%BA%AC%E7%9F%B3%E5%88%BB%E8%89%BA%E6%9C%AF%E5%8D%9A%E7%89%A9%E9%A6%86_%E7%9F%B3%E7%A2%91%E7%BE%A4.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 35 | `luxun` | 北京鲁迅博物馆·故居 / 鲁迅故居正房 | ScareCriterion12 | [北京鲁迅故居正房2023.3.jpg](https://commons.wikimedia.org/wiki/File:%E5%8C%97%E4%BA%AC%E9%B2%81%E8%BF%85%E6%95%85%E5%B1%85%E6%AD%A3%E6%88%BF2023.3.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 36 | `architecture` | 北京古代建筑博物馆·先农坛 / 先农坛建筑 | xiquinhosilva | [Temple of Agriculture - 54790705322.jpg](https://commons.wikimedia.org/wiki/File:Temple_of_Agriculture_-_54790705322.jpg) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 37 | `wall` | 皇城根遗址公园·五四大街段 / 皇城根遗址公园标识 | EditQ | [Imperial City Wall Relics Park.jpg](https://commons.wikimedia.org/wiki/File:Imperial_City_Wall_Relics_Park.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |
| 38 | `forest` | 东小口森林公园 / 东小口森林公园二期·百香园 | Auongkinghe | [东小口森林公园2期 20250913 百香园.jpg](https://commons.wikimedia.org/wiki/File:%E4%B8%9C%E5%B0%8F%E5%8F%A3%E6%A3%AE%E6%9E%97%E5%85%AC%E5%9B%AD2%E6%9C%9F_20250913_%E7%99%BE%E9%A6%99%E5%9B%AD.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | B 仓：尺寸调整、WebP 压缩与版面裁切（转码并适配画幅），保留署名与原图链接，CC BY-SA 派生沿用同方式共享；A 仓未改动、未接入 | 未授权，不接入 |

## 2. 底图、地图数据与原创主视觉

| 类别 | 用途 / 文件 | 作者 | 原图 | 许可版本 | 改动说明 | 授权状态 |
|---|---|---|---|---|---|---|
| 底图瓦片与数据库 | B 仓 `public/maps/jing.webp`、`jingwide.webp`；标签/画幅/站点参考位置 `data/maps.json`、`data/wide.json`、`data/stations.json` | [OpenFreeMap](https://openfreemap.org/) 矢量瓦片；数据来自 [© OpenMapTiles](https://openmaptiles.org/) 与 [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) | OpenFreeMap 矢量瓦片（[OpenMapTiles](https://openmaptiles.org/) / [OpenStreetMap](https://www.openstreetmap.org/copyright) 数据库），非第 1 节照片 | 来源数据库 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)；底图成图与数据库许可分离，重用须保留署名和许可（`docs/视觉素材.md:15`） | B 仓以矢量瓦片绘制中心图与广域图，导出 WebP 底图并叠加标签、画幅与站点参考位置；仅作局部示意，不提供导航/法定边界；A 仓未改动、未接入 | 未授权，不接入 |
| 原创主视觉（横版） | B 仓 `public/lake.webp` | 「行遇」项目原创主题插画（未在文档中具名个人作者） | 无第三方原图；构图取意于颐和园昆明湖、佛香阁与十七孔桥，艺术重组，不能作景点位置证明；画面说明见 `docs/视觉素材.md:9-11` | 未标注（两仓均无项目级 LICENSE） | B 仓为项目生成原创横版插画；A 仓未改动、未接入 | 未授权，不接入 |
| 原创主视觉（竖版） | B 仓 `public/shore.webp` | 「行遇」项目原创主题插画（未在文档中具名个人作者） | 参照横版 `public/lake.webp` 重新构图（按手机视口 4:5）；见 `docs/视觉素材.md:7-11` | 未标注（两仓均无项目级 LICENSE） | B 仓按移动端视口重构图（桥与船下移）；A 仓未改动、未接入 | 未授权，不接入 |
| 品牌图形 | B 仓 `public/favicon.svg` | 「行遇」项目原创纸燕图形（未在文档中具名个人作者） | 无第三方原图；见 `docs/视觉素材.md:7` | 未标注（两仓均无项目级 LICENSE） | B 仓随前端使用；A 仓未改动、未接入 | 未授权，不接入 |

## 3. 字体、网页图标与运行时第三方组件

依据：`docs/视觉素材.md:17`、`docs/THIRD-PARTY-NOTICES.txt:1-233`、`public/fonts/OFL.txt`。

| 类别 | 组件 / 文件 | 作者 | 原图 | 许可版本 | 改动说明 | 授权状态 |
|---|---|---|---|---|---|---|
| 字体 | B 仓 `public/fonts/noto-sans-sc.woff2`（Noto Sans SC, variable font）；许可全文 `public/fonts/OFL.txt` | Copyright 2014–2021 Adobe (`http://www.adobe.com/`)，Reserved Font Name "Source" | [Noto Sans SC](https://fonts.google.com/noto/specimen/Noto+Sans+SC) 字体软件（随附 OFL 许可） | [SIL Open Font License 1.1](https://scripts.sil.org/OFL)（2007-02-26） | B 仓随前端打包并附许可文本，未改动字体文件；A 仓未改动、未接入 | 未授权，不接入 |
| 网页图标 | `lucide-react 0.562.0`（[lucide.dev](https://lucide.dev)） | 部分版权归 Cole Bemis 2013–2023（Feather）；其余归 Lucide Contributors 2025 | 无（图标组件库；见 `docs/THIRD-PARTY-NOTICES.txt:92-133`） | ISC License；Feather 派生部分 MIT License | B 仓随前端打包并保留声明；A 仓未改动、未接入 | 未授权，不接入 |
| 运行时组件 | `react 19.3.1`、`react-dom 19.3.1`（[react.dev](https://react.dev/)） | Meta Platforms, Inc. and affiliates | 无（软件包；见 `docs/THIRD-PARTY-NOTICES.txt:8-59`） | MIT License | B 仓随前端打包并保留声明；A 仓未改动、未接入 | 未授权，不接入 |
| 运行时组件 | `scheduler 0.28.0`（[react.dev](https://react.dev/)） | Meta Platforms, Inc. and affiliates | 无（软件包；见 `docs/THIRD-PARTY-NOTICES.txt:64-87`） | MIT License | B 仓随前端打包并保留声明；A 仓未改动、未接入 | 未授权，不接入 |

## 4. 跨仓代码、数据集与出处文本

| 类别 | 范围 | 作者 | 原图 | 许可版本 | 改动说明 | 授权状态 |
|---|---|---|---|---|---|---|
| 跨仓代码 | B 仓 `server/`、`src/`、`scripts/`、`index.html` 等源码（含照片署名渲染 `server/dialogue.mjs:621-626`、`src/overlays.tsx:656-660,742-760` 与高德导航外链 `src/model.ts:314-318`） | 「行遇」项目贡献者（未具名个人；两仓无项目级 LICENSE） | 无（源码文件；B 仓 2.2.1 `89ca8d2`） | 未标注（无项目级 LICENSE） | 仅只读核对方法与外链模式，未复制、未修改；A 仓未接入 | 未授权，不接入 |
| 跨仓数据文件 | B 仓 `data/photos.json`、`data/beijing.json`、`data/maps.json`、`data/wide.json`、`data/stations.json`、`data/review-snapshots.json`、`data/evidence.json` 等 | 「行遇」项目贡献者（未具名个人；照片各条作者见第 1 节） | 无（数据文件；照片原图见第 1 节，底图源见第 2 节） | 未标注（无项目级 LICENSE；内嵌照片/底图各按其许可） | 仅只读统计许可分布与结构，未复制、未导入；A 仓未接入 | 未授权，不接入 |
| 出处文本与口碑资料 | B 仓 `docs/地点资料索引.md`（124 条资料、112 个不同网址）、`docs/出行估时与口碑.md`（29 行、9 处未收录）、`docs/视觉素材.md` | B 仓整理，各原始链接见原文 | 无（文本与链接清单，不复制条目正文） | 未标注（无项目级 LICENSE；外部站点各自条款） | 仅借鉴分平台/分范围标注与冲突并列展示方法；具体条目与文本未复制、未接入 | 未授权，不接入 |

## 5. 视频外链与 A 仓合成台账占位

对应 `research.md` R10 与 `app/services/evidence.py:855-888,1132-1147,1164-1180`：`license_note` 逐条含「作者 / 原图 / 许可版本 / 改动说明」，演示外链须标「合成 / 演示」且注明「未接入真实」。**合成占位非真实资产，不涉及权利人授权；真实素材仍为「未授权，不接入」**。

| 类型 | 目标 / 城市 | 作者 | 原图 | 许可版本 | 改动说明 | 授权状态 |
|---|---|---|---|---|---|---|
| A 仓合成演示外链（`platform=demo`, `is_demo=true`, `https://example.invalid/013/video/chengdu-tea-demo`） | 合成人民公园茶座 / 成都 | 合成台账 | 无（未接入真实照片/底图/视频） | 合成测试占位 | 无改动；仅主观体验类外链，不抓取、不嵌入、不落库 | 合成占位，非真实资产（不涉及授权；不含未授权真实素材） |
| A 仓合成演示外链（`platform=demo`, `is_demo=true`, `https://example.invalid/013/video/beijing-hutong-demo`） | 合成胡同漫步段 / 北京 | 合成台账 | 无（未接入真实照片/底图/视频） | 合成测试占位 | 无改动；仅主观体验类外链，不抓取、不嵌入、不落库 | 合成占位，非真实资产（不涉及授权；不含未授权真实素材） |
| 真实平台视频（抖音 / B 站 / 小红书 UGC） | 未接入任何具体条目 | 平台 UGC 作者（逐条未确认） | 无（不抓取、不嵌入、不落视频内容） | 平台各自条款，未逐条确认 | 不改动内容；仅保留外链入口契约 | 未授权，不接入 |

## 6. 与 R7 / R10 及 data-model.md §8 的一致性映射

| 依据 | 口径 | 本台账对应位置 |
|---|---|---|
| `research.md` R7 | 证据带来源、时间、出处、客观/主观、可信度与演示标识；按平台总体推荐满意度支撑信源统一调权并接受离线门禁；授权确认后补出处与第三方素材署名台账 | §0 授权总原则、§4 出处文本（仅核对方法，不复制 B 的按账号显式调权口径）、§5 合成演示标识 |
| `research.md` R10 | 视频外链不抓取/不嵌入/不落库；B 仓照片台账 23 CC BY-SA / 13 CC BY / 2 CC0；底图成图与 ODbL 数据库许可分离；两仓无项目级 LICENSE；真实照片、底图与代码跨仓移植须权利人先确认 | §0 许可分布校验、§1 38 条照片、§2 底图与 ODbL 1.0 分离、§3 字体/组件、§4 跨仓代码、§5 视频外链边界 |
| `data-model.md` §8「地图与视频外链.license_note」 | 照片、底图与字体逐条保留作者、原图、许可版本与改动说明；未授权不接入真实资产 | §1–§5 每行均含「作者 / 原图 / 许可版本 / 改动说明 / 授权状态」五列 |
| `spec.md` FR-016 与「授权前置」 | 授权确认后补台账；未授权真实图片与素材不得接入；未授权前仅用合成数据验证 | §0 与 §5（A 仓仅 2 条 `example.invalid` 合成占位） |
| `app/services/evidence.py`（T-U3A） | `ATTRIBUTION_MARKERS`、`build_attribution_ledger()` 与 `validate_video_link()` | §0 字段口径、§5 合成条目与 `license_note` 四要素逐字对齐 |

## 7. 只读验证命令与结果

```powershell
node -e "const fs=require('fs');const p=JSON.parse(fs.readFileSync('D:/fs/workspace/projects/WhereToTravel/data/photos.json','utf8'));const t=fs.readFileSync('specs/013-two-repo-integration/asset-attribution.md','utf8');const ls=Object.values(p).map(v=>v.license);const s=x=>ls.filter(l=>l.startsWith(x)).length;console.log({total:ls.length,bysa:s('CC BY-SA'),by:s('CC BY ')+ls.filter(l=>l==='CC BY').length,cc0:s('CC0'),ledgerRows:(t.match(/^\| \d+ \| `/gm)||[]).length,unauthorized:(t.match(/未授权，不接入/g)||[]).length});"
```

预期输出：`total: 38, bysa: 23, by: 13, cc0: 2, ledgerRows: 38`；`未授权，不接入` 覆盖全部真实资产条目，合成占位单独标注。

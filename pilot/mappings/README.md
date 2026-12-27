# Phoenix 公共接口映射

仅向专用、临时的本机回环实例发送随包合成样例。用官方 OTLP HTTP protobuf 入口 POST /v1/traces，资源属性 openinference.project.name 给出隔离项目。调用层写真实 span 标识、起止与类型，增强层在自定义字符串属性 marow_record 中携带同批规范事件。GET /v1/projects/{project_identifier}/spans 读回。先按内容核验回传字段，再用独立查询核对答案。宿主可保存自定义字段，不代表会自动识别其语义。禁查询内部数据库。

Captain 已有单运行时间线、依赖与重放，未改动桌面插件。本轮不通过标题、目录扫描或会话文本补数据。

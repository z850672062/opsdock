# 命令模板（templates/commands）

本目录存放 OpsDock 内置的命令生成器模板，按厂商分文件：`huawei.yaml`、`h3c.yaml`、`cisco.yaml`、`ruijie.yaml`。
应用启动时会把这些 YAML 同步到数据库（按 `slug` 匹配：新增的插入、内置模板更新定义、保留启用状态）。

## 模板结构

```yaml
templates:
  - slug: huawei-vlan-create          # 唯一标识，小写字母/数字/连字符
    name: 创建 VLAN（批量，带名称）     # 模板名称
    vendor: huawei                    # huawei | h3c | cisco | ruijie
    platform: VRP                     # 适用平台说明
    category: vlan                    # vlan / interface / aggregation / routing / ops / security / other
    keywords: [vlan, 创建vlan, vlan划分]  # 搜索关键词（中英文、别名都放这里）
    description: 一句话说明
    params:                           # 参数定义（可为空数组 []）
      - key: vlan_ids                 # 参数 key（小写字母开头，字母/数字/下划线）
        label: VLAN ID 列表
        type: vlan_list               # text | number | select | switch | port_list | vlan_list | ipv4
        required: true
        default: "10,20,30"
        placeholder: "如 10,20,30-32"
        help: "支持逗号与范围写法"
      - key: name_prefix
        label: 名称前缀
        type: text
        required: true
        default: VLAN
        pattern: "^[A-Za-z0-9_-]{1,20}$"
        pattern_message: "只能包含字母、数字、下划线和连字符"
    body: |                           # Jinja2 模板（沙箱渲染）；以 # 开头的行是注释，会从“纯命令版”去掉
      # 批量创建 VLAN
      {% for id in vlan_ids | expand_vlans %}
      vlan {{ id }}
       description {{ name_prefix }}{{ id }}
       quit
      {% endfor %}
    risk_level: low                   # low | medium | high（high 复制前需勾选“我已核对”）
    risk_note: ""
    examples:                         # 至少一个示例；测试会逐个渲染并校验 expected 中的子串
      - params: { vlan_ids: "10,20", name_prefix: "VLAN" }
        expected: ["vlan 10", "description VLAN10"]
```

## 参数类型与校验

| type | 说明 | 校验 |
| --- | --- | --- |
| `text` | 单行文本 | 可选 `pattern`（整串正则）+ `pattern_message` |
| `number` | 整数 | `min` / `max` |
| `select` | 下拉选择 | `options: [{label, value}]` |
| `switch` | 开关 | 布尔值 |
| `port_list` | 端口列表 | 支持逗号与范围：`GE0/0/1-4,6`（简写数字沿用上一个端口前缀）；最多 128 个 |
| `vlan_list` | VLAN 列表 | `10,20,30-32`，范围 1–4094 |
| `ipv4` | IPv4 地址 | 四段 0–255 |

## 模板中可用的过滤器

| 过滤器 | 示例输入 | 输出 |
| --- | --- | --- |
| `expand_ports` | `"GE0/0/1-4,6"` | `["GE0/0/1", ..., "GE0/0/4", "GE0/0/6"]` |
| `expand_vlans` | `"10,20,30-32"` | `[10, 20, 30, 31, 32]` |
| `vlan_space` | `"10,20,30-32"` | `"10 20 30 to 32"`（华为 / H3C 语法） |
| `vlan_csv` | `"10,20,30-32"` | `"10,20,30-32"`（Cisco / 锐捷语法） |
| `netmask` | `24` | `"255.255.255.0"` |

## 编写约定

- `body` 中用 `#` 开头的整行是注释，生成“纯命令版”时会自动去掉；请保证去掉注释后仍是合法配置。
- 模板渲染使用 Jinja2 沙箱（`StrictUndefined`、`trim_blocks`、`lstrip_blocks`）：未定义的变量会报错，`{% for %}` / `{% if %}` 独占一行即可。
- 破坏性操作（删除 VLAN、shutdown、修改管理口等）请设置 `risk_level: high` 或 `medium`，并写好 `risk_note`。
- 每个模板至少提供一个 `examples`，`expected` 写生成结果中必须出现的行，测试会自动校验。

## 本地验证

```bash
cd backend
python -m pytest tests/test_commands.py -q
```

`test_builtin_templates_and_examples` 会遍历全部内置模板并逐个渲染 examples；新增模板后请跑一遍。

## 在应用里贡献

不想改代码也可以：应用内「命令生成器 → 模板管理」支持新建自定义模板、克隆内置模板、导入 / 导出 JSON / YAML；调好后把导出文件提 PR 到本目录即可。

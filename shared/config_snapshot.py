"""Format configuration reads on the desktop. No device, SSH or service access."""
import csv
from datetime import datetime
from pathlib import Path


def read_catalog(path):
    if not Path(path).is_file():
        return []
    items = []
    with open(path, encoding="utf-8-sig") as stream:
        for line in stream:
            fields = line.rstrip("\r\n").split("\t")
            if not fields[0].strip():
                continue
            fields.extend([""] * (5 - len(fields)))
            key, kind, module, desc, default = (v.strip() for v in fields[:5])
            items.append(dict(key=key, kind=kind, module=module, desc=desc, default=default))
    return items


def _text(value):
    return "" if value is None else str(value).strip()


def has_readings(catalog, live):
    return bool(live) and any(_text(live.get(item["key"])) for item in catalog)


def _comparable(value):
    text = str(value).strip()
    if text.lower() in ("true", "1", "on", "yes", "开"):
        return True
    if text.lower() in ("false", "0", "off", "no", "关"):
        return False
    return text


def snapshot(catalog, connected, live, initial, error=None):
    """An empty current string means unknown, never a catalog or backup value."""
    values = live if connected and live is not None else {}
    items = []
    for definition in catalog:
        key = definition["key"]
        current = _text(values.get(key))
        original = initial.get(key)
        baseline = None if original is None else str(original).strip()
        # 车机 ldvs 里没有这个键（如 fsd-cn 缺 20 个 catalog 键）：current 回落为
        # catalog 默认值（与上游一致），但必须明确标记，不伪装成车机实测值，也不参与"已改动"比较。
        live_missing = bool(connected and live is not None and key not in live)
        source = "offline" if not connected else ("default" if live_missing else "live")
        if live_missing:
            current = _text(definition["default"])
        changed = bool(current and baseline and not live_missing
                       and _comparable(current) != _comparable(baseline))
        items.append(dict(definition, current=current, initial=baseline,
                          changed=changed, editable=True,
                          live_missing=live_missing, source=source))

    received = sum(1 for it in items if it["current"] and not it["live_missing"])
    missing = len(items) - received
    live_missing_count = sum(it["live_missing"] for it in items)
    if not catalog:
        state = "no_catalog"
    elif not connected:
        state = "offline"
    elif not received:
        # 连通但一个 catalog 键都没读到，视为读取失败而非"整表缺键"
        state = "failed"
    else:
        state = "partial" if missing else "complete"
    return dict(tunnel=connected, offline=not received, error=error, state=state,
                checked_at=datetime.now().astimezone().isoformat(timespec="seconds"),
                received=received, missing=missing, live_missing=live_missing_count,
                total=len(items), editable=len(items),
                changed=sum(it["changed"] for it in items), items=items)


def summary(report):
    # Status reports contain neither configuration values nor remote error text.
    return {k: report[k] for k in ("tunnel", "offline", "total", "editable", "changed",
                                   "state", "received", "missing", "live_missing", "checked_at")}


def write_csv(path, report):
    with open(path, "w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["可改", "原始键名", "当前值", "初读值", "中文说明", "模块", "类别", "车机是否有此键"])
        for it in report["items"]:
            writer.writerow(["是" if it["editable"] else "否", it["key"], it["current"],
                             it["initial"], it["desc"], it["module"], it["kind"],
                             "含默认值（本构建无此键）" if it.get("live_missing")
                             else ("-" if it.get("source") == "offline" else "是")])
    return dict(ok=True, path=str(path), count=len(report["items"]))

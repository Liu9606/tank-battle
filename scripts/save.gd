class_name GameSave
## 存档字段安全读取（对应 2D 版 safe_int）

static func safe_int(v: Variant, lo: int = 0, hi: int = 999999999) -> int:
	if v is int:
		return clampi(v, lo, hi)
	if v is float and is_finite(v):
		return clampi(int(v), lo, hi)
	if v is String:
		if v.is_valid_int():
			return clampi(v.to_int(), lo, hi)
	return lo

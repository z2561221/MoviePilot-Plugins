"""铺种来源文件的下载器核验。"""


def verify_data_files(service, source_hash, metadata):
    """核对下载器的实际文件名和大小，拒绝重命名后的不明确映射。"""
    files = service.instance.get_files(source_hash)
    if isinstance(files, dict):
        files = list(files.values())
    if not files:
        raise ValueError("下载器未返回可核验的文件清单")
    actual = []
    for item in files:
        if isinstance(item, dict):
            name = item.get("name")
            length = item.get("size", item.get("length"))
        else:
            name = getattr(item, "name", None)
            length = getattr(item, "size", getattr(item, "length", None))
        if not name or length is None:
            raise ValueError("下载器文件清单缺少路径或长度")
        actual.append([str(name).replace("\\", "/"), int(length)])
    if sorted(actual) != sorted(metadata["files"]):
        raise ValueError("数据文件已重命名或布局变化，无法复用目标路径")

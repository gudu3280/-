"""定向推送 ToolDetection 延迟优化改动（复用 _push.py 的连接/上传函数）
推送清单(仅本次改动的4个后端文件):
  backend/app/services/camera_manager.py         采集线程断流自恢复 + RTSP走TCP + get_frame_if_new
  backend/app/services/tool_detection_service.py process_frame 增加 annotate 开关(去重复绘制) + 去每帧print
  backend/app/services/detector.py               cuDNN EXHAUSTIVE->HEURISTIC + 加载期warmup(消除首帧5.7s)
  backend/app/routers/tool_detection.py          WS循环重构: 帧号优先/先缩放后绘制/渲染入线程池/静态信息只发变化时
推送后在板端 venv 做 py_compile 校验。
"""
import os
from _push import connect, put_file, REPO, RROOT

FILES = [
    ("backend/app/services/camera_manager.py", "backend/app/services/camera_manager.py"),
    ("backend/app/services/tool_detection_service.py", "backend/app/services/tool_detection_service.py"),
    ("backend/app/services/detector.py", "backend/app/services/detector.py"),
    ("backend/app/routers/tool_detection.py", "backend/app/routers/tool_detection.py"),
]


def main():
    c, sftp = connect()
    print("=== 1) 推送 4 个后端改动文件 ===")
    for local_rel, remote_rel in FILES:
        put_file(sftp, os.path.join(REPO, *local_rel.split("/")), RROOT + "/" + remote_rel)

    print("\n=== 2) 板端 py_compile 校验 ===")
    # 已 cd 进 backend，路径需去掉 backend/ 前缀，否则重复拼接报 FileNotFoundError
    pyfiles = " ".join(remote_rel.replace("backend/", "", 1) for _, remote_rel in FILES)
    _, o, e = c.exec_command(
        f"cd {RROOT}/backend && ./venv/bin/python -m py_compile {pyfiles} && echo PYCOMPILE_OK || echo PYCOMPILE_FAIL")
    print(o.read().decode(errors="replace").strip())
    err = e.read().decode(errors="replace").strip()
    if err:
        print("STDERR:", err)

    sftp.close()
    c.close()
    print("\nPUSH_TOOL_FIX_DONE")


if __name__ == "__main__":
    main()

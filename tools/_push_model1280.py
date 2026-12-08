"""推送 1280 输入 ONNX + config.py 到设备(保留板端 640 onnx 作回退)。
推送 -> 板端 py_compile config -> 板端 ORT 确认 1280 onnx 输入形状。重启另行 _restart_backend.sh。
"""
import os
from _push import connect, put_file, REPO, RROOT


def main():
    c, sftp = connect()

    print("=== 1) 推送 1280 ONNX ===")
    put_file(sftp, os.path.join(REPO, "模型", "yolov26n_best_1280.onnx"),
             RROOT + "/模型/yolov26n_best_1280.onnx")

    print("=== 2) 推送 config.py ===")
    put_file(sftp, os.path.join(REPO, "backend", "app", "config.py"),
             RROOT + "/backend/app/config.py")

    print("=== 3) 板端 py_compile config.py ===")
    _, o, e = c.exec_command(
        f"cd {RROOT}/backend && ./venv/bin/python -m py_compile app/config.py "
        f"&& echo PYCOMPILE_OK || echo PYCOMPILE_FAIL")
    print(o.read().decode(errors="replace").strip())

    print("=== 4) 板端 ORT 确认 1280 onnx 输入形状 ===")
    _, o, e = c.exec_command(
        f"cd {RROOT}/backend && ./venv/bin/python -c \"import onnxruntime as ort; "
        f"s=ort.InferenceSession('{RROOT}/模型/yolov26n_best_1280.onnx', "
        f"providers=['CPUExecutionProvider']); print('INPUT', s.get_inputs()[0].shape)\"")
    print(o.read().decode(errors="replace").strip())

    sftp.close()
    c.close()
    print("PUSH_MODEL1280_DONE (下一步: _restart_backend.sh)")


if __name__ == "__main__":
    main()

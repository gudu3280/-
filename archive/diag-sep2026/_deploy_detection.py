"""推送 detection.py 到板端 + py_compile 校验 + 确认参数"""
import paramiko, os

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('192.168.10.36', username='mic-711on',
          key_filename=os.path.expanduser('~/.ssh/id_ed25519'), timeout=15)
s = c.open_sftp()
s.put(r'backend\app\routers\detection.py',
      '/home/mic-711on/shi_yan_shi_an_qun1/backend/app/routers/detection.py')
print('uploaded detection.py')

cmd = ("cd /home/mic-711on/shi_yan_shi_an_qun1/backend && "
       "./venv/bin/python -m py_compile app/routers/detection.py && echo PYCOMPILE_OK && "
       "grep -nE 'DISPLAY_WIDTH = |STREAM_MAX_FPS = |jpeg_quality=' app/routers/detection.py | head -3")
_, o, e = c.exec_command(cmd)
print(o.read().decode(errors='replace'))
err = e.read().decode(errors='replace').strip()
if err:
    print('STDERR:', err)
s.close()
c.close()

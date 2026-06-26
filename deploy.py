import paramiko
import os
import stat

HOST = "118.178.254.79"
PORT = 22
USERNAME = "root"
PASSWORD = "@Zhishu123"

PROJECT_DIR = r"d:\1工作文件\AI项目\语音输入2"
REMOTE_DIR = "/www/wwwroot/jd_goods_api"

UPLOAD_FILES = [
    "app.py",
    "huajuanyun_client.py",
    "jd_client.py",
    "database.py",
    "goods_service.py",
    "scheduler.py",
    "requirements.txt",
    "templates/index.html",
    "templates/library.html",
]

def ssh_exec(ssh, command, timeout=60):
    print(f"  $ {command}")
    stdin, stdout, stderr = ssh.exec_command(command, timeout=timeout)
    output = stdout.read().decode('utf-8', errors='ignore')
    error = stderr.read().decode('utf-8', errors='ignore')
    if output.strip():
        print(f"  {output.strip()}")
    if error.strip():
        print(f"  [ERR] {error.strip()}")
    return output, error

def sftp_upload(sftp, local_path, remote_path):
    remote_dir = os.path.dirname(remote_path)
    try:
        sftp.stat(remote_dir)
    except IOError:
        sftp.mkdir(remote_dir)
        print(f"  创建目录: {remote_dir}")
    
    sftp.put(local_path, remote_path)
    print(f"  上传: {os.path.basename(local_path)} -> {remote_path}")

print("=" * 60)
print("  部署 Flask 项目到服务器")
print("=" * 60)

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

try:
    print(f"\n[1] 连接服务器...")
    ssh.connect(HOST, port=PORT, username=USERNAME, password=PASSWORD, timeout=30)
    sftp = ssh.open_sftp()
    print("  ✅ 连接成功!")
    
    print(f"\n[2] 创建项目目录 {REMOTE_DIR}...")
    ssh_exec(ssh, f"mkdir -p {REMOTE_DIR}")
    ssh_exec(ssh, f"mkdir -p {REMOTE_DIR}/templates")
    
    print(f"\n[3] 上传项目文件...")
    for f in UPLOAD_FILES:
        local_path = os.path.join(PROJECT_DIR, f)
        remote_path = f"{REMOTE_DIR}/{f}"
        if os.path.exists(local_path):
            sftp_upload(sftp, local_path, remote_path)
        else:
            print(f"  ⚠️  文件不存在: {f}")
    
    print(f"\n[4] 创建虚拟环境并安装依赖...")
    ssh_exec(ssh, f"cd {REMOTE_DIR} && python3 -m venv venv")
    ssh_exec(ssh, f"cd {REMOTE_DIR} && source venv/bin/activate && pip install --upgrade pip")
    ssh_exec(ssh, f"cd {REMOTE_DIR} && source venv/bin/activate && pip install -r requirements.txt", timeout=180)
    
    print(f"\n[5] 初始化数据库...")
    ssh_exec(ssh, f"cd {REMOTE_DIR} && source venv/bin/activate && python -c \"from database import init_db; init_db(); print('DB init OK')\"")
    
    print(f"\n[6] 测试启动 Flask...")
    ssh_exec(ssh, f"cd {REMOTE_DIR} && source venv/bin/activate && python -c \"from app import app; print('Flask import OK')\"")
    
    print(f"\n[7] 创建 gunicorn 启动脚本...")
    start_script = f"""#!/bin/bash
cd {REMOTE_DIR}
source venv/bin/activate
gunicorn -w 2 -b 0.0.0.0:5000 -k gevent app:app --daemon --pid {REMOTE_DIR}/gunicorn.pid --access-logfile {REMOTE_DIR}/access.log --error-logfile {REMOTE_DIR}/error.log
"""
    sftp_open = sftp.file(f"{REMOTE_DIR}/start.sh", "w")
    sftp_open.write(start_script)
    sftp_open.close()
    ssh_exec(ssh, f"chmod +x {REMOTE_DIR}/start.sh")
    
    print(f"\n[8] 创建停止脚本...")
    stop_script = f"""#!/bin/bash
if [ -f {REMOTE_DIR}/gunicorn.pid ]; then
    kill $(cat {REMOTE_DIR}/gunicorn.pid)
    rm -f {REMOTE_DIR}/gunicorn.pid
    echo "Stopped"
else
    echo "Not running"
fi
"""
    sftp_open = sftp.file(f"{REMOTE_DIR}/stop.sh", "w")
    sftp_open.write(stop_script)
    sftp_open.close()
    ssh_exec(ssh, f"chmod +x {REMOTE_DIR}/stop.sh")
    
    print(f"\n[9] 启动服务...")
    ssh_exec(ssh, f"cd {REMOTE_DIR} && ./start.sh")
    
    import time
    time.sleep(3)
    
    print(f"\n[10] 检查服务状态...")
    ssh_exec(ssh, f"ps aux | grep gunicorn | grep -v grep")
    ssh_exec(ssh, f"netstat -tlnp | grep 5000 || ss -tlnp | grep 5000")
    
    print(f"\n[11] 测试 API...")
    ssh_exec(ssh, f'curl -s http://127.0.0.1:5000/ | head -20')
    
    print(f"\n{'='*60}")
    print("  ✅ 部署完成!")
    print(f"{'='*60}")
    print(f"  项目目录: {REMOTE_DIR}")
    print(f"  访问地址: http://{HOST}:5000")
    print(f"  启动: {REMOTE_DIR}/start.sh")
    print(f"  停止: {REMOTE_DIR}/stop.sh")
    
except Exception as e:
    print(f"\n  ❌ 部署失败: {e}")
    import traceback
    traceback.print_exc()
finally:
    try:
        sftp.close()
    except:
        pass
    ssh.close()
    print("\n连接已关闭")

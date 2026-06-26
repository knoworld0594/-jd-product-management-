#!/bin/bash

echo "=========================================="
echo "  京东联盟商品库 - 一键部署脚本"
echo "  适用于: CentOS 7.x + 宝塔面板"
echo "=========================================="
echo ""

PROJECT_DIR="/www/wwwroot/jd_goods"
SERVICE_NAME="jd-goods"
PORT=5000

echo "[1/7] 检查并安装 Python3..."
if ! command -v python3 &> /dev/null; then
    yum install -y python3 python3-pip
fi
PYTHON_VERSION=$(python3 --version)
echo "  Python 版本: $PYTHON_VERSION"

echo ""
echo "[2/7] 创建项目目录..."
mkdir -p $PROJECT_DIR
mkdir -p $PROJECT_DIR/templates
mkdir -p $PROJECT_DIR/logs
echo "  项目目录: $PROJECT_DIR"

echo ""
echo "[3/7] 上传项目文件..."
echo "  请手动上传以下文件到 $PROJECT_DIR:"
echo "    - app_prod.py (重命名为 app.py)"
echo "    - huajuanyun_client.py"
echo "    - jd_client.py"
echo "    - database.py"
echo "    - goods_service.py"
echo "    - scheduler.py"
echo "    - requirements.txt"
echo "    - templates/index.html"
echo "    - templates/library.html"

echo ""
echo "[4/7] 安装 Python 依赖..."
cd $PROJECT_DIR
pip3 install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

echo ""
echo "[5/7] 初始化数据库..."
python3 -c "from database import init_db; init_db()"

echo ""
echo "[6/7] 配置 systemd 服务..."
cat > /etc/systemd/system/$SERVICE_NAME.service << EOF
[Unit]
Description=JD Goods Flask App
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$PROJECT_DIR
ExecStart=/usr/local/bin/gunicorn -w 4 -b 0.0.0.0:$PORT -k gevent --timeout 120 --access-logfile $PROJECT_DIR/logs/access.log --error-logfile $PROJECT_DIR/logs/error.log app:app
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable $SERVICE_NAME
systemctl start $SERVICE_NAME

echo ""
echo "[7/7] 配置定时同步服务..."
cat > /etc/systemd/system/$SERVICE_NAME-scheduler.service << EOF
[Unit]
Description=JD Goods Scheduler
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$PROJECT_DIR
ExecStart=/usr/bin/python3 scheduler.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable $SERVICE_NAME-scheduler

echo ""
echo "=========================================="
echo "  部署完成！"
echo "=========================================="
echo ""
echo "服务状态:"
systemctl status $SERVICE_NAME --no-pager
echo ""
echo "访问地址: http://服务器IP:$PORT"
echo "商品库页面: http://服务器IP:$PORT/library"
echo ""
echo "常用命令:"
echo "  启动服务: systemctl start $SERVICE_NAME"
echo "  停止服务: systemctl stop $SERVICE_NAME"
echo "  重启服务: systemctl restart $SERVICE_NAME"
echo "  查看日志: journalctl -u $SERVICE_NAME -f"
echo ""
echo "宝塔面板配置:"
echo "  1. 在宝塔面板 -> 安全 -> 开放端口 $PORT"
echo "  2. 阿里云安全组也需要开放 $PORT 端口"
echo ""

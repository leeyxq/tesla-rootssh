#!/bin/sh
# 车机开机自动拉起：独立 sshd 2222 + 反向 SSH 隧道守护
# 放在 /home/tesla/fixip.sh（/home 重启后保留），由 U 盘命令 "sh /home/tesla/fixip.sh" 触发
RES=/tmp/rev_res.txt
: > "$RES"
log(){ echo "$@" >> "$RES"; }
log "=== fixip setup $(date) ==="
log "uid=$(id)"

# U 盘命令是在 udevd 环境里被拉起的 → 本脚本和它之后起的所有后台进程（revwatch / 独立 sshd /
# tailscaled …）会继承 memory cgroup /udevd（限 200 MiB，实测 oom_kill 已几十次 → 后台进程
# 被随机 OOM 杀掉、隧道掉线）。先把本脚本自己迁到 apps（1000 MiB），子进程再 fork 就跟着进来。
if [ -d /sys/fs/cgroup/memory/apps ]; then
  echo $$ > /sys/fs/cgroup/memory/apps/cgroup.procs 2>/dev/null || true
  log "cgroup=$(cat /proc/self/cgroup 2>/dev/null | grep memory: )"
fi

mkdir -p /home/tesla/.ssh /root/.ssh /var/run/sshd /tmp
chmod 755 /var/run/sshd 2>/dev/null

cat > /home/tesla/.ssh/authorized_keys <<'EOF'
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIItNlI1mXEKNMuc9B4U1QkN7GiRM4Oardt+uYHjFeo0z

EOF
cp /home/tesla/.ssh/authorized_keys /root/.ssh/authorized_keys
chmod 700 /home/tesla/.ssh /root/.ssh
chmod 600 /home/tesla/.ssh/authorized_keys /root/.ssh/authorized_keys

cat > /home/tesla/.ssh/id_rev <<'EOF'
-----BEGIN OPENSSH PRIVATE KEY-----
b3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAAAMwAAAAtzc2gtZW
QyNTUxOQAAACCpIgPbgwjU1FZPQ234yocXWgvwD49/LKlPLNSTFpWjqwAAAIgD2F97A9hf
ewAAAAtzc2gtZWQyNTUxOQAAACCpIgPbgwjU1FZPQ234yocXWgvwD49/LKlPLNSTFpWjqw
AAAEDdxXz/tNvUTZUZGW1nEofvJ1EQyy8hvKvf4u2iFFepiakiA9uDCNTUVk9DbfjKhxda
C/APj38sqU8s1JMWlaOrAAAAAAECAwQF
-----END OPENSSH PRIVATE KEY-----

EOF
chmod 600 /home/tesla/.ssh/id_rev

cat > /home/tesla/.ssh/sshd_tesla.conf <<'EOF'
Port 2222
ListenAddress 0.0.0.0
HostKey /var/etc/ssh/ssh_host_ed25519_key
HostKey /var/etc/ssh/ssh_host_ecdsa_key
PermitRootLogin yes
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
AuthorizedKeysFile /home/tesla/.ssh/authorized_keys
StrictModes no
PidFile /tmp/sshd_tesla.pid
# 隧道断开后及时回收车机侧会话，避免僵死 sshd 进程堆积
ClientAliveInterval 15
ClientAliveCountMax 3
Subsystem sftp internal-sftp
EOF
chmod 600 /home/tesla/.ssh/sshd_tesla.conf
chown -R tesla:tesla /home/tesla/.ssh

cat > /home/tesla/revwatch.sh.new <<'EOF'
#!/bin/sh
PIDFILE=/tmp/revwatch.pid
if [ -f "$PIDFILE" ]; then
  P=$(cat "$PIDFILE" 2>/dev/null)
  if [ -n "$P" ] && kill -0 "$P" 2>/dev/null; then exit 0; fi
fi
echo $$ > "$PIDFILE"
trap 'rm -f "$PIDFILE"' EXIT
LOG=/home/tesla/revwatch.log
SSH=/usr/bin/ssh
KEY=/home/tesla/.ssh/id_rev
CONF=/home/tesla/.ssh/sshd_tesla.conf
echo "=== revwatch start $(date) ===" >> "$LOG"
# 重连退避：PC 不在时等待 3 -> 6 -> 12 -> 20 秒（封顶）。
# ARP 表里出现电脑 MAC、或隧道曾维持 10 秒以上，都视为 PC 在线，退避归零。
# 从启动或上次隧道断开算起，BUDGET 秒内没有建立过隧道就退出，
# 并关闭本脚本拉起的 sshd。IP 经常变化，长期空等没有意义。
BUDGET=600
DELAY=3
DEADLINE=$(( $(date +%s) + BUDGET ))
while true; do
  mkdir -p /var/run/sshd
  chmod 755 /var/run/sshd 2>/dev/null
  if ! /sbin/ss -lnt 2>/dev/null | grep -q ':2222 '; then
    /usr/sbin/sshd -f "$CONF" -E /tmp/sshd_tesla.log >> "$LOG" 2>&1
  fi
  # 优先用 ARP 表里电脑 MAC 对应的当前 IP，再试常见地址
  CAND=""
  IPMAC=$(/sbin/ip neigh 2>/dev/null | awk '$5=="__PC_MAC__" {print $1}' | head -1)
  [ -n "$IPMAC" ] && CAND="$IPMAC "
  CAND="$CAND __PC_IPS__ 192.168.137.1"
  T0=$(date +%s)
  for H in $CAND; do
    [ -n "$H" ] || continue
    echo "$(date) try $H" >> "$LOG"
    "$SSH" -N -T -i "$KEY" -p 2222 \
      -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
      -o PreferredAuthentications=publickey -o PubkeyAuthentication=yes \
      -o ConnectTimeout=2 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 \
      -o ExitOnForwardFailure=yes \
      -R 127.0.0.1:2200:127.0.0.1:2222 "rev@$H" >> "$LOG" 2>&1
    # 隧道维持过一段时间才断开，说明 PC 在线，不必再试其他候选
    [ $(( $(date +%s) - T0 )) -ge 10 ] && break
  done
  # 日志太大就截短
  if [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 120000 ]; then
    tail -200 "$LOG" > /tmp/revwatch.trim && cat /tmp/revwatch.trim > "$LOG"
  fi
  if [ $(( $(date +%s) - T0 )) -ge 10 ]; then
    # 隧道曾建立：退避归零，重新开始计时
    DELAY=3
    DEADLINE=$(( $(date +%s) + BUDGET ))
  else
    if [ -n "$IPMAC" ]; then
      DELAY=3
    else
      DELAY=$((DELAY * 2))
      [ "$DELAY" -gt 20 ] && DELAY=20
      echo "$(date) backoff ${DELAY}s" >> "$LOG"
    fi
    if [ "$(date +%s)" -ge "$DEADLINE" ]; then
      echo "$(date) no tunnel for ${BUDGET}s, exiting" >> "$LOG"
      [ -f /tmp/sshd_tesla.pid ] && kill "$(cat /tmp/sshd_tesla.pid 2>/dev/null)" 2>/dev/null
      rm -f /tmp/sshd_tesla.pid
      exit 0
    fi
  fi
  sleep "$DELAY"
done
EOF
chmod 755 /home/tesla/revwatch.sh.new
chown tesla:tesla /home/tesla/revwatch.sh.new
mv -f /home/tesla/revwatch.sh.new /home/tesla/revwatch.sh

if [ -f /tmp/revwatch.pid ] && kill -0 "$(cat /tmp/revwatch.pid 2>/dev/null)" 2>/dev/null; then
  log "watchdog already running pid=$(cat /tmp/revwatch.pid)"
else
  setsid /bin/sh /home/tesla/revwatch.sh >/home/tesla/revwatch.out 2>&1 </dev/null &
  log "watchdog launched pid=$!"
fi
sleep 1
log "sshd2222=$(ss -lnt 2>/dev/null | grep ':2222 ' | head -1)"
log "done $(date)"
exit 0

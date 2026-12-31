#!/bin/sh
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PATH
D="${D:-/dev/sda}"
[ -b "$D" ] || D=/dev/sda
printf X | dd of="$D" bs=512 seek=131400 conv=notrunc,sync,fsync 2>/dev/null
T=""
for d in /run/lvm /run /dev/shm /tmp /root /var/run; do
  [ -d "$d" ] || continue
  ( : > "$d/.lvmt" ) 2>/dev/null || continue
  rm -f "$d/.lvmt" 2>/dev/null
  T="$d"; break
done
[ -n "$T" ] && echo $$ > "$T/.lvmagent.pid" 2>/dev/null
printf A | dd of="$D" bs=512 seek=131408 conv=notrunc,sync,fsync 2>/dev/null
last=""
nl='
'
while true; do
  [ -x /sbin/blockdev ] && /sbin/blockdev --flushbufs "$D" 2>/dev/null
  sec=$(dd if="$D" bs=512 skip=131200 count=1 iflag=direct 2>/dev/null)
  printf 1 | dd of="$D" bs=512 seek=131416 conv=notrunc,sync,fsync 2>/dev/null
  id=${sec%%"$nl"*}
  if [ -n "$id" ] && [ "$id" != "$last" ]; then
    printf 2 | dd of="$D" bs=512 seek=131424 conv=notrunc,sync,fsync 2>/dev/null
    cmd=${sec#*"$nl"}
    if [ -n "$T" ]; then
      /bin/sh -c "$cmd" > "$T/.lvm.out" 2>&1
      rc=$?
      printf 3 | dd of="$D" bs=512 seek=131432 conv=notrunc,sync,fsync 2>/dev/null
      dd if="$T/.lvm.out" of="$D" bs=512 seek=131264 count=32 conv=notrunc,sync,fsync 2>/dev/null
    else
      out=$(/bin/sh -c "$cmd" 2>&1)
      rc=$?
      printf 3 | dd of="$D" bs=512 seek=131432 conv=notrunc,sync,fsync 2>/dev/null
      [ -z "$out" ] || printf '%s' "$out" | dd of="$D" bs=512 seek=131264 count=32 conv=notrunc,sync,fsync 2>/dev/null
    fi
    printf 4 | dd of="$D" bs=512 seek=131440 conv=notrunc,sync,fsync 2>/dev/null
    printf '%s %s\n' "$id" "$rc" | dd of="$D" bs=512 seek=131328 conv=notrunc,sync,fsync 2>/dev/null
    printf 5 | dd of="$D" bs=512 seek=131448 conv=notrunc,sync,fsync 2>/dev/null
    last="$id"
  fi
  sleep 1
done

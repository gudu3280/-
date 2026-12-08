#!/bin/bash
set -e
cd /tmp
wget -q https://dl.influxdata.com/influxdb/releases/influxdb_1.8.10_arm64.deb
dpkg -i influxdb_1.8.10_arm64.deb
systemctl enable --now influxdb
sleep 3
influx -execute 'CREATE DATABASE labsafety'
influx -execute 'SHOW DATABASES'
echo INFLUX_READY

import sys
sys.path.insert(0, "/home/orangepi/Desktop/shi_yan_shi_an_qun1/backend")
from app.services.plc_service_auto import plc_service

print("== write D680(smoking)=1 ==")
ok = plc_service._modbus_write_register(680, 1)
print("write ok:", ok, "readback:", plc_service._modbus_read_register(680))

print("== write D681(fire)=1 ==")
ok = plc_service._modbus_write_register(681, 1)
print("write ok:", ok, "readback:", plc_service._modbus_read_register(681))

print("== reset both to 0 ==")
plc_service._modbus_write_register(680, 0)
plc_service._modbus_write_register(681, 0)
print("D680:", plc_service._modbus_read_register(680), "D681:", plc_service._modbus_read_register(681))

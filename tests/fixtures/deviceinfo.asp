<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
<title>Synthetic device info fixture</title>
</head>
<body>
<script type="text/javascript">
function stDeviceInfo(domain, SerialNumber, HardwareVersion, SoftwareVersion, ModelName, VendorID, ReleaseTime, Mac, Description, ManufactureInfo, DeviceAlias) {
  this.domain = domain;
  this.SerialNumber = SerialNumber;
  this.HardwareVersion = HardwareVersion;
  this.SoftwareVersion = SoftwareVersion;
  this.ModelName = ModelName;
  this.VendorID = VendorID;
  this.ReleaseTime = ReleaseTime;
  this.Mac = Mac;
  this.Description = Description;
  this.ManufactureInfo = ManufactureInfo;
  this.DeviceAlias = DeviceAlias;
}

function ONTInfo(domain, ONTID, Status) {
  this.domain = domain;
  this.ONTID = ONTID;
  this.Status = Status;
}

var ontPonMode = 'epon';
var ontInfos = new Array(null);
var ontEPONInfos = new Array(new ONTInfo("InternetGatewayDevice.X_HW_DEBUG.OAM.ONT","0","ONLINE"), null);
var deviceInfos = new Array(new stDeviceInfo("InternetGatewayDevice.DeviceInfo","48575443AABBCCDD","180F.A","V5R020C00S200","HS8145C5","HWTC","2020-08-29_23:21:27 ","02:00:00:00:00:04","EchoLife HS8145C5 GPON/EPON Terminal (SYNTHETIC)","2150083918SYNTHETIC.C502",""), null);
var cpuUsed = '10%';
var memUsed = '31%';
var IsDefaultPwd = '1';
var systemdsttime = '2026-01-02 11:11:46+00:00';
var opticInfo = '-15.50';
</script>
</body>
</html>

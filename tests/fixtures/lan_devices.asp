<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
<title>Synthetic LAN device fixture</title>
</head>
<body>
<!-- All names, IP addresses, and MAC addresses in this fixture are fictional. -->
<script type="text/javascript">
var UserDevinfo = new Array(
  new USERDevice("InternetGatewayDevice.LANDevice.1.X_HW_UserDev.1","192.168.100.37","02:00:00:00:00:01","LAN4","DHCP","MSFT 5.0","Online","ETH","4:52","Example-Laptop","1","0","0","","0","0"),
  new USERDevice("InternetGatewayDevice.LANDevice.1.X_HW_UserDev.2","192.168.100.67","02:00:00:00:00:02","SSID1","DHCP","android-dhcp-17","Online","WIFI","2:34","Example-Pixel-6-Pro","1","1","0","","0","0"),
  new USERDevice("InternetGatewayDevice.LANDevice.1.X_HW_UserDev.3","192.168.100.92","02:00:00:00:00:03","SSID1","DHCP","dhcpcd 4.0.15","Offline","WIFI","11:17","Example-Tablet","1","1","0","Example tablet","0","0"),
  null
);

function stWifiWorkingMode(domain, WifiMode, IPAddress, MacAddress) {
  this.domain = domain;
  this.WifiMode = WifiMode;
  this.IPAddress = IPAddress;
  this.MacAddress = MacAddress;
}

var WifiWorkingModes = new Array(
  new stWifiWorkingMode("InternetGatewayDevice.LANDevice.1.WLANConfiguration.1.AssociatedDevice.1","11bgn","192.168.100.67","02:00:00:00:00:02"),
  new stWifiWorkingMode("InternetGatewayDevice.LANDevice.1.WLANConfiguration.1.AssociatedDevice.2","11bgn","192.168.100.92","02:00:00:00:00:03"),
  null
);
</script>
</body>
</html>

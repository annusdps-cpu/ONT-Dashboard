<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
<title>Synthetic WLAN fixture</title>
</head>
<body>
<input type="hidden" name="onttoken" id="hwonttoken" value="synthetic-token" />
<script type="text/javascript">
var wifiPasswordMask='0';
var HiLinkRoll = '1';
var kppUsedFlag = '';
var WPS20AuthSupported = '0';

var WlanWifiArr = new Array(
  new stWlanWifi("InternetGatewayDevice.LANDevice.1.WLANConfiguration.1","ath0","1","Home 2.4","11bgn","0","100","US","1","0"),
  new stWlanWifi("InternetGatewayDevice.LANDevice.1.WLANConfiguration.9","ath8","1","Home 5","11ac","0","100","US","1","3"),
  null
);
var WlanArr = new Array(
  new stWlan("InternetGatewayDevice.LANDevice.1.WLANConfiguration.1","ath0","1","Home 2.4","1","32","1","WPAand11i","None","None","1","104-bit","TKIPEncryption","PSKAuthentication","AESEncryption","PSKAuthentication","TKIPandAESEncryption","PSKAuthentication","3600","192.168.0.100","1812","11111111","1","InternetGatewayDevice.LANDevice.1.WiFi.Radio.1","SMS4","WAPIPSK","192.168.100.200","3810","2","0","0"),
  new stWlan("InternetGatewayDevice.LANDevice.1.WLANConfiguration.9","ath8","1","Home 5","1","32","1","WPAand11i","None","None","1","104-bit","TKIPEncryption","PSKAuthentication","AESEncryption","PSKAuthentication","TKIPandAESEncryption","PSKAuthentication","3600","192.168.0.100","1812","22222222","1","InternetGatewayDevice.LANDevice.1.WiFi.Radio.2","SMS4","WAPIPSK","192.168.100.200","3810","2","0","0"),
  null
);
var wpaPskKey = new Array(
  new stPreSharedKey("InternetGatewayDevice.LANDevice.1.WLANConfiguration.1.PreSharedKey.1","oldpass24",""),
  new stPreSharedKey("InternetGatewayDevice.LANDevice.1.WLANConfiguration.9.PreSharedKey.1","oldpass5g",""),
  null
);
</script>
</body>
</html>

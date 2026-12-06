<!doctype html>
<html>
<head>
<script type="text/javascript">
var enableFilter = '1';
var Mode = '0';
function stMacFilter(domain, SSIDName, MACAddress)
{
   this.domain = domain;
   this.SSIDName = SSIDName;
   this.MACAddress = MACAddress;
}
var MacFilterSrc = new Array(new stMacFilter("InternetGatewayDevice.X_HW_Security.WLANMacFilter.1","SSID-1","02:00:00:00:00:05"),new stMacFilter("InternetGatewayDevice.X_HW_Security.WLANMacFilter.2","SSID-9","02:00:00:00:00:05"),null);
var MacFilter = new Array();
</script>
</head>
<body>
<input type="hidden" name="onttoken" id="hwonttoken" value="synthetic-wlan-token">
</body>
</html>

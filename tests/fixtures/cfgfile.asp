<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
<title>Synthetic configuration fixture</title>
</head>
<body>
<input type="hidden" name="onttoken" id="hwonttoken" value="synthetic-token" />
<script type="text/javascript">
function SaveandReboot()
{
  document.getElementById("frmCfgFile").action = "set.cgi?x=InternetGatewayDevice.X_HW_DEBUG.SSP.DBSave&y=InternetGatewayDevice.X_HW_DEBUG.SMP.DM.ResetBoard&RequestFile=html/ssmp/cfgfile/cfgfile.asp";
  document.getElementById("frmCfgFile").submit();
}
</script>
</body>
</html>

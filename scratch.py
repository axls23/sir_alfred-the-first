import win32com.client

try:
    conn = win32com.client.Dispatch('ADODB.Connection')
    conn.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
    rs = win32com.client.Dispatch('ADODB.Recordset')
    rs.Open("SELECT System.ItemPathDisplay, System.Size FROM SystemIndex WHERE System.Size > 10000000", conn)
    
    count = 0
    while not rs.EOF and count < 5:
        print(rs.Fields.Item("System.ItemPathDisplay").Value)
        rs.MoveNext()
        count += 1
    print("Success")
except Exception as e:
    print(f"Error: {e}")

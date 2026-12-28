import asyncio
from pathlib import Path
import sys
import shutil
import tempfile
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as temp:
        game=Path(temp)/'Game'
        shutil.copytree(root/'tests/Fine',game)
        params=StdioServerParameters(command=sys.executable,args=[str(root/'ue_mcp.py'),str(game)])
        async with stdio_client(params) as (read,write), ClientSession(read,write) as client:
            await client.initialize()
            assert len((await client.list_tools()).tools)==6
            async def call(name,**args):
                result=await client.call_tool(name,args)
                assert not result.isError,result
                return result.structuredContent
            assert (await call('scan_project'))['errors']==0
            assert (await call('compare_scan'))['initial']
            assert (await call('full_check'))['codeScore']==100
            assert (await call('impact',kind='Files',node='Source/Fine/Door.h'))['total']==1
            shutil.copytree(root/'tests/Broken',game,dirs_exist_ok=True)
            assert (await call('compare_scan'))['newCount']>0
            assert 'Lamp.h' in (await call('repair_context'))['text']
            assert (await client.call_tool('impact',{'kind':'Files','node':'../outside'})).isError
            print('MCP stdio integration passed')

asyncio.run(main())

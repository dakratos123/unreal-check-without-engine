"""Local read-only MCP server bound to one explicitly chosen UE project."""
from pathlib import Path
import argparse
import os
import stat

from mcp.server.fastmcp import FastMCP
import check_suite as suite
import project_insights as pi
import ue_review as review
import unreal_check as uc


def server(project,db=None):
    path=Path(project).resolve(strict=True)
    if path.is_file() and path.suffix not in ('.uproject','.uplugin'):
        raise ValueError('Select a game folder, .uproject or .uplugin')
    root=review.root_of(path)
    app=FastMCP('Unreal Check')
    last=None

    def guard():
        # Reject redirected inputs, including Windows junctions, before reading.
        def fail(exc):
            raise exc
        for parent,dirs,names in os.walk(root,onerror=fail):
            dirs[:]=[d for d in dirs if d not in uc.SKIP]
            for name in dirs+names:
                f=Path(parent)/name
                mode=f.lstat()
                if (f.is_symlink() or getattr(mode,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT
                        or not (stat.S_ISDIR(mode.st_mode) or stat.S_ISREG(mode.st_mode))):
                    raise ValueError('Unsupported linked or special file in project')
    guard()

    @app.tool()
    def scan_project(offset:int=0,limit:int=40)->dict[str,object]:
        """Run static checks and page through findings. No builds or writes."""
        guard()
        report=uc.scan(path)
        findings=report.pop('findings')
        return dict(report,findings=findings[max(offset,0):max(offset,0)+min(100,max(1,limit))])

    @app.tool()
    def full_check()->dict[str,object]:
        """Summarize offline checks, assets and optimization without disclosing tool paths."""
        guard()
        report=suite.full(path,api_db=db)
        result=report['suite']
        result.pop('doctor')
        result['optimization']=result['optimization'][:40]
        return result

    @app.tool()
    def compare_scan()->dict[str,object]:
        """Save an in-memory baseline and return changes since the preceding compare_scan."""
        nonlocal last
        guard()
        current=uc.scan(path)
        new,resolved=review.compare(current,last) if last else ([],0)
        first=last is None
        last=current
        return dict(initial=first,newCount=len(new),new=new[:40],resolved=resolved,errors=current['errors'])

    @app.tool()
    def repair_context()->dict[str,object]:
        """Return a short remediation handoff including nearby project source lines."""
        guard()
        data=suite.handoff(root,uc.scan(path),last)
        data['new']=data['new'][:20]
        return data

    @app.tool()
    def impact(kind:str,node:str)->dict[str,object]:
        """Find dependent Files, Modules, Classes or Methods for an exact indexed node."""
        guard()
        edges=pi.reverse(pi.index(root)['graphs'][kind])
        if node not in edges:
            raise ValueError('Unknown node')
        result=pi.reach(edges,node)
        return dict(total=len(result),users=result[:100])

    @app.tool()
    def lookup_api(symbol:str)->dict[str,object]:
        """Look up a class or Class::Method in the operator-configured engine index."""
        if not db:
            raise ValueError('Start server with --api-db')
        import ue_api
        return ue_api.lookup(db,symbol)

    return app


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project',type=Path)
    parser.add_argument('--api-db',type=Path)
    args=parser.parse_args()
    server(args.project,args.api_db).run(transport='stdio')

"""Source-bound planar duct connection requirements; never a fitting design."""
import argparse
import json
import ezdxf
from .duct_junctions import inspect as inspect, review


def from_workflow(plan, directory, native_task, output):
    from .workflow import verify, local_path
    return review(plan, directory, native_task, output, verify=verify, local_path=local_path, read_dxf=ezdxf.readfile)


def source_schedule(plan, workflow, native_task):
    from .workflow import verify, local_path
    from .duct_flow_paths import source_schedule as read_schedule
    return read_schedule(plan, workflow, native_task, verify=verify, local_path=local_path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan'); parser.add_argument('workflow'); parser.add_argument('native_task'); parser.add_argument('--out', required=True)
    args = parser.parse_args(); print(json.dumps(from_workflow(args.plan, args.workflow, args.native_task, args.out)['counts'], indent=2))
    raise SystemExit(2)

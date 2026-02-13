"""Simple text report generator for inference results."""

def generate_report(results):
    return "\n".join([str(r) for r in results])

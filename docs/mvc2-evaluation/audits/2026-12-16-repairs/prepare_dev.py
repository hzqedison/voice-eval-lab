"""Copy only verified development pairs into an ignored, local annotation directory."""
from windows import pairs, root, sha, Path, sys
from scripts.tools import acoustic_blind as blind

def prepare():
    records = []
    for saved,pair in pairs():
        path, = [p for p in root.rglob('output.mp3') if sha(p.read_bytes()) == saved['output_sha']]
        samples,rate = blind.acoustic.decode(pair[1], True)
        records.append(dict(source=saved['dry_sha'],dry=saved['dry_sha'],output=saved['output_sha'],
                            dry_path=str(path.with_name("dry.wav")), output_path=str(path), scene="singing",
                            duration=round(len(samples)*1000/rate),exposed=True))
    assert len(records)==3
    folder = Path("results")/("a24-development-"+blind.digest(blind.canonical(blind.policy()))[:12])
    registry = [{k:v for k,v in r.items() if not k.endswith("_path")} for r in records]
    plan = blind.prepare(folder, records, registry)
    saved = blind.verify(folder/"plan.json",plan)
    assert all(r["split"]=="development" for r in saved["key"])
    print(folder,plan)

if __name__=="__main__":
    prepare()

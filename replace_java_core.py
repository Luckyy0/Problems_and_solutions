import os
import glob

# Paths to process
paths = [
    '/home/lucky/Project/Problems_and_solutions/Prompt/00-Project/**/*.md',
    '/home/lucky/Project/Problems_and_solutions/Prompt/01-Authoring/**/*.md'
]

# Files to exclude
exclude_files = [
    '18-Backend-Problems-Curriculum.md'
]

replacements = [
    ("Java Core Book Generation Specification", "Backend Problems Book Generation Specification"),
    ("JCBGS", "BPSBGS"),
    ("Java Core Curriculum", "Backend Problems Curriculum"),
    ("giáo trình Java Core", "giáo trình Backend Problems"),
    ("Java Core", "Backend Problems")
]

for path_pattern in paths:
    for filepath in glob.glob(path_pattern, recursive=True):
        basename = os.path.basename(filepath)
        if basename in exclude_files:
            continue
        
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
            
        new_content = content
        for old, new in replacements:
            new_content = new_content.replace(old, new)
            
        if new_content != content:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(new_content)
            print(f"Updated: {filepath}")

print("Mass replacement completed successfully.")

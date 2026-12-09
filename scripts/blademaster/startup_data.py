"""Native starting cloth, unarmed and Common language for human class 10."""
from dbc import DBCError

PROFICIENCIES=((415,9078),(162,203),(98,668))

def append_starting_proficiencies(tables):
    rc=tables['skillraceclassinfo']; rc.require(8)
    abilities=tables['skilllineability']; abilities.require(14)
    for skill,spell in PROFICIENCIES:
        if any((r:=rc.words(raw))[1]==skill and r[3]==512 for raw in rc.records):
            raise DBCError('Starting proficiency is already defined for class 10')
        donors=[rc.words(raw) for raw in rc.records if (r:=rc.words(raw))[1]==skill and r[2]&1 and not r[5]]
        if not donors: raise DBCError('Missing native human skill donor '+str(skill))
        row=list(donors[0]);row[0:4]=[rc.next_id(),skill,1,512];rc.append(row)
        donors=[abilities.words(raw) for raw in abilities.records if (r:=abilities.words(raw))[1]==skill and r[2]==spell]
        if not donors: raise DBCError('Missing native proficiency ability '+str(spell))
        if any(r[4]==512 for r in donors): raise DBCError('Ability is already defined for class 10')
        row=list(donors[0]);row[0:10]=[abilities.next_id(),skill,spell,1,512,0,0,1,0,2]
        row[10:14]=[0]*4;abilities.append(row)

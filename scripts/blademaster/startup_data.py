"""Cloth proficiency for the new class; preserves existing DBC records."""
from dbc import DBCError


def append_cloth(tables):
    rc=tables['skillraceclassinfo']; rc.require(8)
    abilities=tables['skilllineability']; abilities.require(14)
    required=((rc,1,415,3),(abilities,2,9078,4))
    for table,field,value,class_field in required:
        rows=[table.words(r) for r in table.records]
        if any(r[field]==value and r[class_field]&512 for r in rows):
            raise DBCError('Cloth is already enabled for class 10')
    donors=[rc.words(r) for r in rc.records if rc.words(r)[1]==415]
    if len(donors)!=1: raise DBCError('Expected one native cloth skill donor')
    row=list(donors[0]);row[0:4]=[rc.next_id(),415,1,512];rc.append(row)
    donors=[abilities.words(r) for r in abilities.records if abilities.words(r)[2]==9078]
    if not donors: raise DBCError('Missing native cloth proficiency ability')
    row=list(donors[0]);row[0:10]=[abilities.next_id(),415,9078,1,512,0,0,1,0,2]
    row[10:14]=[0]*4;abilities.append(row)

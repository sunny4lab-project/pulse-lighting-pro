"""Shared, explicit mappings from integration events to preview executors."""
SOURCES=("obs","propresenter","atem","wing","pulse-studio")


def route_event(source,event):
    if source not in SOURCES or not isinstance(event,str) or not 1<=len(event)<=256 or not event.isprintable():
        raise ValueError("Unknown integration source or invalid event")
    return source,event


def validate_route(source,event,bank,slot):
    key=route_event(source,event)
    if type(bank) is not int or type(slot) is not int or not 1<=bank<=9999 or not 0<=slot<10:
        raise ValueError("Invalid executor")
    return key,(bank,slot)


def encode_routes(routes):
    if len(routes)>1024:
        raise ValueError("Integration mapping limit reached")
    return [[*key,*target] for key,target in routes.items()]


def decode_routes(items):
    if not isinstance(items,list) or len(items)>1024:
        raise ValueError("Invalid integration mappings")
    routes={}
    for item in items:
        if not isinstance(item,list) or len(item)!=4:
            raise ValueError("Invalid integration mapping")
        key,target=validate_route(*item)
        if key in routes:
            raise ValueError("Duplicate integration mapping")
        routes[key]=target
    return routes


def presenter_event(name,index):
    return f"{index+1}:{name}"

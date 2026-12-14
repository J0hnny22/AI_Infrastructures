import os

import uvicorn


if __name__=='__main__':
    if os.getenv('MEDIFLOW_DATABASE') == 'postgres':
        from postgres.load import load_database
    else:
        from load import load_database
    load_database()
    uvicorn.run('api:app',host='0.0.0.0',port=8000)


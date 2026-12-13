import uvicorn
from load import load_database
if __name__=='__main__':
    load_database()
    uvicorn.run('api:app',host='0.0.0.0',port=8000)


// A picture that only signed-in people of the company may see: fetched with the token and shown from memory, never by a public link.
import { useEffect, useState } from 'react';

export default function SecureImage({api,token,path,alt,className,version}:{api:string;token:string;path:string;alt:string;className?:string;version?:string|number|null}){
  const [state,setState] = useState<{url:string;type:string}|null>(null);
  const [failed,setFailed] = useState(false);
  useEffect(()=>{
    let alive=true;let made='';
    setState(null);setFailed(false);
    void fetch(`${api}${path}`,{headers:{Authorization:`Bearer ${token}`},cache:'no-store'})
      .then(async r=>{if(!r.ok)throw new Error('denied');return r.blob();})
      .then(blob=>{if(!alive)return;made=URL.createObjectURL(blob);setState({url:made,type:blob.type});})
      .catch(()=>{if(alive)setFailed(true);});
    return ()=>{alive=false;if(made)URL.revokeObjectURL(made);};
  },[api,token,path,version]);
  if(failed)return <span className={className} role="img" aria-label={alt}>—</span>;
  if(!state)return <span className={className} aria-busy="true">…</span>;
  if(state.type==='application/pdf')return <a className={className} href={state.url} target="_blank" rel="noreferrer">PDF</a>;
  return <a href={state.url} target="_blank" rel="noreferrer"><img className={className} loading="lazy" src={state.url} alt={alt}/></a>;
}

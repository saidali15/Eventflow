import {Link} from 'react-router-dom'
import {ExternalLink,Fingerprint} from 'lucide-react'
import {apiDocs,publisherUrl} from './api'
import {Button,Empty,Panel,Title} from './ui'

export default function Guide({kind}: {kind:string}) {
  if(kind==='traces')return <><Title name="Traces" note="Inspect distributed request and delivery spans."/><Panel>
    <Empty text="Distributed tracing is not configured."><Fingerprint size={21}/></Empty></Panel></>
  const url=publisherUrl()
  return <><Title name={kind==='guide'?'Integration Guide':'API Reference'} note="Bring an external publisher into your EventFlow workspace."
    action={<Button asChild><a href={apiDocs()} target="_blank" rel="noreferrer">OpenAPI documentation <ExternalLink size={15}/></a></Button>}/>
    <Panel title="Getting started"><ol className="guide-list"><li>Create an <Link to="/environments">environment</Link> and generate a publishing <Link to="/keys">API key</Link>.</li>
      <li>Register a webhook <Link to="/endpoints">endpoint</Link> and configure an exact event-type <Link to="/routing">subscription</Link>.</li>
      <li>Publish through your application or <Link to="/studio">Developer Studio</Link>. Open the <Link to="/events">Event Stream</Link> to verify the result.</li></ol></Panel>
    <Panel title="Publish an event" note={'POST '+url}><p>Supply <code>event_type</code>, <code>source</code> and a JSON object as <code>payload</code>. The optional <code>external_event_id</code> identifies an event in your application.</p>
      <h3>cURL</h3><pre className="wrap">{'curl '+url+' -H "Authorization: Bearer $EVENTFLOW_KEY" -H "Content-Type: application/json" -d \'{"event_type":"order.created","source":"orders","payload":{}}\''}</pre>
      <h3>Python</h3><pre className="wrap">{'import os\nimport httpx\n\nhttpx.post("'+url+'",\n    headers={"Authorization": "Bearer " + os.environ["EVENTFLOW_KEY"]},\n    json={"event_type": "order.created", "source": "orders", "payload": {}}\n).raise_for_status()'}</pre>
      <h3>JavaScript</h3><pre className="wrap">{'await fetch("'+url+'", {\n  method: "POST",\n  headers: {"Authorization": "Bearer " + process.env.EVENTFLOW_KEY, "Content-Type": "application/json"},\n  body: JSON.stringify({event_type: "order.created", source: "orders", payload: {}})\n});'}</pre>
    </Panel><Panel title="Responses and errors"><p>HTTP 202 confirms the database committed the event and its pending delivery records. The response includes the event ID and match counts. When RabbitMQ and workers are configured, delivery attempts are recorded asynchronously.</p>
      <p>Errors include a code, message and request ID. Common statuses are 401 for invalid credentials, 403 for insufficient permissions, 404 for an inaccessible resource, 409 for conflicts, 413 for oversized requests and 422 for invalid input.</p></Panel>
  </>
}

import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';

const host = await import(pathToFileURL(process.argv[2]).href);
const denied = operation => assert.throws(operation, error => error === 'access-denied');
for (const family of ['ipv4', 'ipv6']) {
  denied(() => host.tcpCreateSocket.createTcpSocket(family));
  denied(() => host.udpCreateSocket.createUdpSocket(family));
}
const network = host.instanceNetwork.instanceNetwork();
denied(() => host.ipNameLookup.resolveAddresses(network, 'example.invalid'));
for (const [Resource, method] of [
  [host.tcp.TcpSocket, 'startConnect'],
  [host.udp.UdpSocket, 'startBind'],
  [host.udp.IncomingDatagramStream, 'receive'],
  [host.udp.OutgoingDatagramStream, 'send'],
  [host.ipNameLookup.ResolveAddressStream, 'resolveNextAddress'],
]) denied(() => new Resource()[method]());
assert.deepEqual(host.preopens.getDirectories(), []);
console.log('TCP/UDP creation, DNS, resource methods, and empty filesystem preopens verified');

package lab.telemetry;

import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.IdentityHashMap;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import javax.inject.Named;
import javax.inject.Singleton;
import org.apache.maven.eventspy.EventSpy;
import org.apache.maven.execution.MavenExecutionRequest;
import org.apache.maven.execution.MavenExecutionResult;
import org.eclipse.aether.artifact.Artifact;
import org.eclipse.aether.metadata.Metadata;
import org.eclipse.aether.spi.connector.transport.http.HttpTransporterException;
import org.eclipse.aether.transfer.AbstractTransferListener;
import org.eclipse.aether.transfer.TransferEvent;
import org.eclipse.aether.transfer.TransferResource;
import org.eclipse.aether.util.listener.ChainedTransferListener;

/** Maven 3.10.0 core extension, built only from the engine fixture and Maven's own libraries. */
@Named("gp-resolver-meter")
@Singleton
public final class ResolverMeter extends AbstractTransferListener implements EventSpy {
    private static final int LIMIT = 65536;
    private static final class Counts {
        long initiated, failed, starts, restarts, bytes, failedBytes;

        void write(ByteBuffer out) {
            out.putLong(initiated).putLong(failed).putLong(starts).putLong(restarts)
                    .putLong(bytes).putLong(failedBytes);
        }
    }

    private static final class Active {
        final Counts group;
        long bytes;
        boolean started, corrupt, reread;

        Active(Counts group) {
            this.group = group;
            group.initiated++;
        }
    }

    private final Counts[] groups = {new Counts(), new Counts(), new Counts(), new Counts()};
    private final IdentityHashMap<TransferResource, Active> active = new IdentityHashMap<>();
    private int peak, corruptions, rate, server, other, events;
    private long first, last;
    private FileChannel file;
    private Mac binding;
    private boolean attached, finished, invalid;

    private Counts kind(TransferResource resource) {
        Object object = resource.getResource();
        if (object instanceof Metadata) return groups[2];
        if (object instanceof Artifact a) {
            if ("pom".equals(a.getExtension())) return groups[0];
            if ("jar".equals(a.getExtension())) return groups[1];
        }
        return groups[3];
    }

    @Override public void init(Context context) {}

    @Override public synchronized void onEvent(Object value) {
        try {
            if (value instanceof MavenExecutionRequest request) {
                if (attached || finished) {
                    invalid = true;
                    return;
                }
                attached = true;
                // Consume the host challenge before loading the project. Nothing is passed
                // through the command line, log, environment or Surefire properties.
                Path path = Path.of(System.getProperty("user.home"), ".gp-resolver-v1");
                file = FileChannel.open(path, StandardOpenOption.READ, StandardOpenOption.WRITE,
                        LinkOption.NOFOLLOW_LINKS);
                ByteBuffer key = ByteBuffer.allocate(32);
                if (file.size() != 32 || file.read(key) != 32) {
                    invalid = true;
                    return;
                }
                file.truncate(0);
                binding = Mac.getInstance("HmacSHA256");
                binding.init(new SecretKeySpec(key.array(), "HmacSHA256"));
                request.setTransferListener(ChainedTransferListener.newInstance(request.getTransferListener(), this));
            } else if (value instanceof MavenExecutionResult) {
                if (finished || !attached) invalid = true;
                finished = true;
            }
        } catch (Exception | LinkageError failure) {
            invalid = true;
        }
    }

    private synchronized void record(TransferEvent event) {
        if (invalid) return;
        try {
            if (event.getRequestType() != TransferEvent.RequestType.GET) return;
            if (++events > 1_000_000 || finished) {
                invalid = true;
                return;
            }
            TransferResource resource = event.getResource();
            Active row = active.get(resource);
            if (event.getType() == TransferEvent.EventType.INITIATED) {
                Counts counts = kind(resource);
                if (row != null || active.size() >= 128 || counts.initiated >= LIMIT) {
                    invalid = true;
                    return;
                }
                if (peak == 0) first = System.nanoTime();
                active.put(resource, new Active(counts));
                peak = Math.max(peak, active.size());
                return;
            }
            if (row == null) {
                invalid = true;
                return;
            }
            Counts counts = row.group;
            switch (event.getType()) {
                case STARTED -> {
                    if (row.started) {
                        if (!row.corrupt || row.reread) invalid = true;
                        row.reread = true;
                        counts.restarts++;
                    }
                    counts.starts++;
                    row.started = true;
                    row.corrupt = false;
                }
                case PROGRESSED -> {
                    if (!row.started || row.corrupt) invalid = true;
                    // Delta from the buffer delivered to Resolver, including repeated writes.
                    int bytes = event.getDataLength();
                    counts.bytes += bytes;
                    row.bytes += bytes;
                }
                case CORRUPTED -> {
                    // Strict BasicRepositoryConnector 2.0.24 signals only the
                    // retryable first mismatch. HTTP retries are below this layer.
                    if (!row.started || row.corrupt || row.reread) invalid = true;
                    corruptions++;
                    row.corrupt = true;
                }
                case FAILED, SUCCEEDED -> {
                    last = System.nanoTime();
                    active.remove(resource);
                    if (event.getType() == TransferEvent.EventType.FAILED) {
                        counts.failed++;
                        counts.failedBytes += row.bytes;
                        Exception error = event.getException();
                        if (error != null && error.getCause() instanceof HttpTransporterException http) {
                            int code = http.getStatusCode();
                            if (code == 429) rate++;
                            else if (code >= 500 && code <= 599) server++;
                            else if (code >= 400 && code <= 499) other++;
                        }
                    } else if (!row.started || row.corrupt) invalid = true;
                }
                default -> invalid = true;
            }
        } catch (RuntimeException | LinkageError failure) {
            invalid = true;
        }
    }

    @Override public void transferInitiated(TransferEvent e) { record(e); }
    @Override public void transferStarted(TransferEvent e) { record(e); }
    @Override public void transferProgressed(TransferEvent e) { record(e); }
    @Override public void transferCorrupted(TransferEvent e) { record(e); }
    @Override public void transferSucceeded(TransferEvent e) { record(e); }
    @Override public void transferFailed(TransferEvent e) { record(e); }

    @Override public synchronized void close() {
        if (file == null) return;
        try (FileChannel output = file) {
            if (output.size() != 0 || !finished || invalid || !active.isEmpty()) {
                output.write(ByteBuffer.wrap(new byte[]{1}), 0);
                return;
            }
            ByteBuffer data = ByteBuffer.allocate(4 + 30 * Long.BYTES);
            data.putInt(0x47504d31).putLong(last - first).putLong(peak).putLong(corruptions)
                    .putLong(rate).putLong(server).putLong(other);
            for (Counts group : groups) group.write(data);
            byte[] tag = binding.doFinal(data.array());
            output.write(new ByteBuffer[]{data.flip(), ByteBuffer.wrap(tag)});
        } catch (Exception | LinkageError ignored) {
            // The host rejects a missing or incomplete frame independently of Maven's result.
        }
    }
}
